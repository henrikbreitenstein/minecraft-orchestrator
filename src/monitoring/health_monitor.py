
import asyncio
import logging
from datetime import datetime, timezone

from src.clients.client import ClientStatus
from src.clients.client_manager import ClientManager
from src.infrastructure.event_bus import EventBus, EventType


class HealthMonitor:
    """Monitors client heartbeats and detects unresponsive clients."""

    def __init__(
        self,
        client_manager: ClientManager,
        heartbeat_interval: float = 5,
        connection_timeout: float = 30,
        event_bus: EventBus | None = None,
        logger: logging.Logger | None = None,
    ):
        if heartbeat_interval <= 0:
            raise ValueError("heartbeat_interval must be greater than zero.")

        if connection_timeout <= 0:
            raise ValueError("connection_timeout must be greater than zero.")

        self.client_manager = client_manager
        self.heartbeat_interval = heartbeat_interval
        self.connection_timeout = connection_timeout
        self.event_bus = event_bus
        self.logger = logger or logging.getLogger("health_monitor")

        self._stop_event = asyncio.Event()
        self._task: asyncio.Task | None = None

    async def check_clients(self) -> list[str]:
        """Check connected clients and mark stale clients as ERROR."""

        now = datetime.now(timezone.utc)
        unhealthy_clients = []

        for client in self.client_manager.get_all_clients():
            if client.status != ClientStatus.CONNECTED:
                continue

            last_heartbeat = client.last_heartbeat

            if last_heartbeat is None:
                elapsed = float("inf")
            else:
                if last_heartbeat.tzinfo is None:
                    last_heartbeat = last_heartbeat.replace(
                        tzinfo=timezone.utc
                    )

                elapsed = (now - last_heartbeat).total_seconds()

            if elapsed > self.connection_timeout:
                error_message = (
                    f"Heartbeat timeout: no heartbeat received for "
                    f"{elapsed:.1f} seconds."
                )

                client.set_error(error_message)
                unhealthy_clients.append(client.client_id)

                self.logger.warning(
                    "Client %s marked as ERROR: %s",
                    client.client_id,
                    error_message,
                )

                if self.event_bus is not None:
                    await self.event_bus.publish(
                        EventType.CLIENT_ERROR,
                        {
                            "client_id": client.client_id,
                            "error": error_message,
                        },
                    )

        return unhealthy_clients

    async def run(self):
        """Run health checks continuously until stopped."""

        current_task = asyncio.current_task()

        if self._task is not current_task:
            raise RuntimeError(
                "Use start() to launch the health monitor."
            )

        self.logger.info("Health monitor started.")

        try:
            while not self._stop_event.is_set():
                await self.check_clients()

                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(),
                        timeout=self.heartbeat_interval,
                    )
                except asyncio.TimeoutError:
                    pass

        finally:
            self._task = None
            self.logger.info("Health monitor stopped.")

    def start(self) -> asyncio.Task:
        """Start the monitor as a background task."""

        if self._task is not None and not self._task.done():
            raise RuntimeError("Health monitor is already running.")

        self._stop_event.clear()
        self._task = asyncio.create_task(self.run())

        return self._task

    async def stop(self):
        """Stop the background health monitor."""

        task = self._task

        if task is None:
            return

        self._stop_event.set()

        if task is not asyncio.current_task():
            await task

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

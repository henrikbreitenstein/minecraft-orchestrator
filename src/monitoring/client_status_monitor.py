
import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from src.clients.client import ClientStatus
from src.clients.client_manager import ClientManager


@dataclass
class ClientStatusEntry:
    client_id: str
    status: str
    team_id: str | None
    last_heartbeat: datetime | None
    heartbeat_age_seconds: float | None
    error_message: str | None


@dataclass
class ClientStatusSnapshot:
    timestamp: datetime
    total_clients: int
    connected_clients: int
    available_clients: int
    error_clients: int
    disconnected_clients: int
    status_counts: dict[str, int]
    clients: list[ClientStatusEntry]


class ClientStatusMonitor:
    def __init__(
        self,
        client_manager: ClientManager,
        interval: float = 10.0,
        logger=None,
    ):
        if interval <= 0:
            raise ValueError("Monitoring interval must be positive.")

        self.client_manager = client_manager
        self.interval = interval
        self.logger = logger or logging.getLogger(__name__)

        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()

    def get_snapshot(self) -> ClientStatusSnapshot:
        """Collect a read-only snapshot of all registered clients."""
        now = datetime.now(timezone.utc)
        clients = self.client_manager.get_all_clients()

        entries = []

        for client in clients:
            heartbeat_age = None

            if client.last_heartbeat is not None:
                heartbeat_age = (
                    now - client.last_heartbeat
                ).total_seconds()

            entries.append(
                ClientStatusEntry(
                    client_id=client.client_id,
                    status=client.status.value,
                    team_id=client.team_id,
                    last_heartbeat=client.last_heartbeat,
                    heartbeat_age_seconds=heartbeat_age,
                    error_message=client.error_message,
                )
            )

        status_counts = {
            status.value: sum(
                1 for client in clients
                if client.status == status
            )
            for status in ClientStatus
        }

        return ClientStatusSnapshot(
            timestamp=now,
            total_clients=len(clients),
            connected_clients=status_counts[ClientStatus.CONNECTED.value],
            available_clients=status_counts[ClientStatus.OFFLINE.value],
            error_clients=status_counts[ClientStatus.ERROR.value],
            disconnected_clients=status_counts[ClientStatus.DISCONNECTED.value],
            status_counts=status_counts,
            clients=entries,
        )

    def format_report(self, snapshot: ClientStatusSnapshot | None = None) -> str:
        """Format a snapshot as a human-readable status report."""
        snapshot = snapshot or self.get_snapshot()

        lines = [
            "========== CLIENT STATUS ==========",
            f"Timestamp: {snapshot.timestamp.isoformat()}",
            f"Total clients: {snapshot.total_clients}",
            f"Connected: {snapshot.connected_clients}",
            f"Available: {snapshot.available_clients}",
            f"Reserved for manual control: {snapshot.status_counts[ClientStatus.MANUAL.value]}",
            f"Disconnected: {snapshot.disconnected_clients}",
            f"Errors: {snapshot.error_clients}",
            "-----------------------------------",
        ]

        for client in snapshot.clients:
            heartbeat = (
                f"{client.heartbeat_age_seconds:.1f}s ago"
                if client.heartbeat_age_seconds is not None
                else "Never"
            )

            team = client.team_id or "Unassigned"

            lines.append(
                f"{client.client_id} | "
                f"{client.status} | "
                f"{team} | "
                f"Heartbeat: {heartbeat}"
            )

            if client.error_message:
                lines.append(f"  Error: {client.error_message}")

        lines.append("===================================")

        return "\n".join(lines)

    async def run(self):
        """Periodically log client status reports."""
        if self._task is not asyncio.current_task():
            raise RuntimeError(
                "ClientStatusMonitor.run() must be started using start()."
            )

        while not self._stop_event.is_set():
            snapshot = self.get_snapshot()
            self.logger.info("\n%s", self.format_report(snapshot))

            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.interval,
                )
            except asyncio.TimeoutError:
                pass

    def start(self):
        """Start periodic status reporting."""
        if self.is_running:
            raise RuntimeError("Client status monitor is already running.")

        self._stop_event.clear()
        self._task = asyncio.create_task(self.run())

    async def stop(self):
        """Stop periodic status reporting."""
        if self._task is None:
            return

        self._stop_event.set()
        await self._task
        self._task = None

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()


import logging
from typing import Callable

from src.clients.client import ClientStatus
from src.clients.client_manager import ClientManager
from src.clients.lifecycle import ClientLifecycle
from src.connections.base_transport import BaseTransport
from src.infrastructure.event_bus import EventBus, EventType


class ConnectionManager:
    """Coordinates client connections through transport implementations."""

    def __init__(
        self,
        client_manager: ClientManager,
        lifecycle: ClientLifecycle,
        transport_factory: Callable[[], BaseTransport],
        event_bus: EventBus | None = None,
        logger: logging.Logger | None = None,
    ):
        self.client_manager = client_manager
        self.lifecycle = lifecycle
        self.transport_factory = transport_factory
        self.event_bus = event_bus
        self.logger = logger or logging.getLogger("connection_manager")

        self.transports: dict[str, BaseTransport] = {}

    def _get_client(self, client_id: str):
        try:
            return self.client_manager.get_client(client_id)
        except KeyError:
            raise ValueError(
                f"Client '{client_id}' does not exist."
            ) from None

    async def _publish_error(self, client_id: str, error: str):
        if self.event_bus is not None:
            await self.event_bus.publish(
                EventType.CLIENT_ERROR,
                {
                    "client_id": client_id,
                    "error": error,
                },
            )

    async def connect_client(self, client_id: str) -> bool:
        """Initialize and connect one client."""

        client = self._get_client(client_id)

        await self.lifecycle.start_client(client_id)

        transport = self.transport_factory()

        transport.set_disconnect_callback(
            self._handle_transport_disconnect
        )
        set_heartbeat_callback = getattr(
            transport,
            "set_heartbeat_callback",
            None,
        )
        if set_heartbeat_callback is not None:
            set_heartbeat_callback(self.lifecycle.record_heartbeat)

        self.transports[client_id] = transport

        try:
            connected = await transport.connect(client_id)

            if not connected:
                raise ConnectionError(
                    f"Transport failed to connect '{client_id}'."
                )

            await self.lifecycle.mark_connected(client_id)

            self.logger.info("Client %s connected successfully.", client_id)
            return True

        except Exception as exc:
            client.set_error(str(exc))

            try:
                await transport.disconnect(client_id)
            except Exception:
                self.logger.exception(
                    "Failed to clean up transport for %s.",
                    client_id,
                )

            self.logger.exception("Connection failed for %s.", client_id)
            await self._publish_error(client_id, str(exc))

            return False

    async def _handle_transport_disconnect(
        self,
        client_id: str,
        reason: str,
    ) -> None:
        client = self._get_client(client_id)

        if client.status in (
            ClientStatus.OFFLINE,
            ClientStatus.DISCONNECTED,
        ):
            return

        self.logger.warning(
            "Client %s disconnected unexpectedly: %s",
            client_id,
            reason,
        )

        await self.lifecycle.disconnect_client(client_id)

    async def disconnect_client(self, client_id: str) -> None:
        """Disconnect one client and update its lifecycle state."""

        client = self._get_client(client_id)
        transport = self.transports.get(client_id)

        try:
            if transport is not None:
                await transport.disconnect(client_id)
        finally:
            if client.status not in (
                ClientStatus.OFFLINE,
                ClientStatus.DISCONNECTED,
            ):
                await self.lifecycle.disconnect_client(client_id)

        self.logger.info("Client %s disconnected.", client_id)

    async def disconnect_all(self) -> None:
        """Disconnect all clients managed by this connection manager."""

        for client_id in list(self.transports):
            await self.disconnect_client(client_id)

        self.logger.info("All managed connections closed.")

    def is_connected(self, client_id: str) -> bool:
        """Check the transport's connection state."""

        transport = self.transports.get(client_id)

        return (
            transport is not None
            and transport.is_connected(client_id)
        )

    async def send_chat(self, client_id: str, text: str) -> None:
        transport = self.transports.get(client_id)
        if transport is None or not hasattr(transport, "send_chat"):
            raise RuntimeError(f"Client '{client_id}' has no command-capable transport.")
        await transport.send_chat(client_id, text)

    async def move_keyboard(self, client_id: str, keys: list[str], duration_ms: int = 500) -> None:
        transport = self.transports.get(client_id)
        if transport is None or not hasattr(transport, "move_keyboard"):
            raise RuntimeError(f"Client '{client_id}' has no keyboard-control transport.")
        await transport.move_keyboard(client_id, keys, duration_ms)

    async def stop_movement(self, client_id: str) -> None:
        transport = self.transports.get(client_id)
        if transport is None or not hasattr(transport, "stop_movement"):
            raise RuntimeError(f"Client '{client_id}' has no keyboard-control transport.")
        await transport.stop_movement(client_id)

    @property
    def connected_count(self) -> int:
        return sum(
            1
            for client_id in self.transports
            if self.is_connected(client_id)
        )

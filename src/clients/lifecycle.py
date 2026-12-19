
import logging

from src.clients.client import ClientStatus
from src.clients.client_manager import ClientManager
from src.infrastructure.event_bus import EventBus, EventType


class ClientLifecycle:
    """Manages the asynchronous lifecycle of Minecraft client objects."""

    def __init__(
        self,
        client_manager: ClientManager,
        event_bus: EventBus | None = None,
        logger: logging.Logger | None = None,
    ):
        self.client_manager = client_manager
        self.event_bus = event_bus
        self.logger = logger or logging.getLogger("client_lifecycle")

    def _get_client(self, client_id: str):
        try:
            return self.client_manager.get_client(client_id)
        except KeyError:
            raise ValueError(
                f"Client '{client_id}' does not exist."
            ) from None

    async def _publish(self, event_type: EventType, data: dict):
        if self.event_bus is not None:
            await self.event_bus.publish(event_type, data)

    async def start_client(self, client_id: str):
        """Prepare a client and mark it as ready to connect."""

        client = self._get_client(client_id)

        if client.status not in (
            ClientStatus.OFFLINE,
            ClientStatus.DISCONNECTED,
        ):
            raise RuntimeError(
                f"Cannot start client '{client_id}' from status "
                f"'{client.status.value}'."
            )

        try:
            client.set_status(ClientStatus.INITIALIZING)
            self.logger.info("Initializing client %s.", client_id)

            client.set_status(ClientStatus.CONNECTING)
            self.logger.info("Client %s is ready to connect.", client_id)

        except Exception as exc:
            client.set_error(str(exc))
            self.logger.exception("Failed to initialize client %s.", client_id)

            await self._publish(
                EventType.CLIENT_ERROR,
                {"client_id": client_id, "error": str(exc)},
            )
            raise

    async def mark_connected(self, client_id: str):
        """Record that the transport has successfully connected."""

        client = self._get_client(client_id)

        if client.status != ClientStatus.CONNECTING:
            raise RuntimeError(
                f"Cannot mark client '{client_id}' as connected "
                f"from status '{client.status.value}'."
            )

        client.set_status(ClientStatus.CONNECTED)
        client.heartbeat()

        self.logger.info("Client %s connected.", client_id)

        await self._publish(
            EventType.CLIENT_CONNECTED,
            {"client_id": client_id},
        )

    async def record_heartbeat(self, client_id: str):
        """Update the heartbeat timestamp of a connected client."""

        client = self._get_client(client_id)

        if not client.is_connected:
            raise RuntimeError(
                f"Cannot record heartbeat for disconnected client '{client_id}'."
            )

        client.heartbeat()

    async def disconnect_client(self, client_id: str):
        """Mark a client as disconnected."""

        client = self._get_client(client_id)

        if client.status in (
            ClientStatus.OFFLINE,
            ClientStatus.DISCONNECTED,
        ):
            return

        client.set_status(ClientStatus.DISCONNECTED)

        self.logger.info("Client %s disconnected.", client_id)

        await self._publish(
            EventType.CLIENT_DISCONNECTED,
            {"client_id": client_id},
        )

    async def stop_all(self):
        """Disconnect every client that is not already offline."""

        clients = self.client_manager.get_all_clients()

        for client in clients:
            if client.status not in (
                ClientStatus.OFFLINE,
                ClientStatus.DISCONNECTED,
            ):
                await self.disconnect_client(client.client_id)

        self.logger.info("All clients have been stopped.")

    @property
    def connected_count(self) -> int:
        return self.client_manager.connected_count

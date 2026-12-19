
import asyncio

from src.connections.base_transport import BaseTransport


class MockTransport(BaseTransport):
    """Simulates client connections without network access."""

    def __init__(
        self,
        connect_delay: float = 0,
        failing_clients: set[str] | None = None,
    ):
        if connect_delay < 0:
            raise ValueError("connect_delay cannot be negative.")

        self.connect_delay = connect_delay
        self.failing_clients = failing_clients or set()
        self.connected_clients: set[str] = set()

    async def connect(self, client_id: str) -> bool:
        if self.connect_delay:
            await asyncio.sleep(self.connect_delay)

        if client_id in self.failing_clients:
            raise ConnectionError(
                f"Simulated connection failure for '{client_id}'."
            )

        self.connected_clients.add(client_id)
        return True

    async def disconnect(self, client_id: str) -> None:
        self.connected_clients.discard(client_id)

    def is_connected(self, client_id: str) -> bool:
        return client_id in self.connected_clients

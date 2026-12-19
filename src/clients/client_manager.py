

from src.clients.client import MinecraftClient, ClientStatus


class ClientManager:
    """Manages all Minecraft clients."""

    def __init__(self):
        self.clients: dict[str, MinecraftClient] = {}

    def register_client(self, client: MinecraftClient) -> None:
        """Register a new client."""
        if client.client_id in self.clients:
            raise ValueError(
                f"Client '{client.client_id}' is already registered."
            )

        self.clients[client.client_id] = client

    def create_client(self, client_id: str) -> MinecraftClient:
        """Create and register a new client."""
        client = MinecraftClient(client_id=client_id)
        self.register_client(client)
        return client

    def get_client(self, client_id: str) -> MinecraftClient:
        """Retrieve a client by ID."""
        try:
            return self.clients[client_id]
        except KeyError:
            raise KeyError(f"Client '{client_id}' does not exist.")

    def remove_client(self, client_id: str) -> None:
        """Remove a registered client."""
        if client_id not in self.clients:
            raise KeyError(f"Client '{client_id}' does not exist.")

        del self.clients[client_id]

    def get_all_clients(self) -> list[MinecraftClient]:
        """Return all registered clients."""
        return list(self.clients.values())

    def get_clients_by_status(
        self, status: ClientStatus
    ) -> list[MinecraftClient]:
        """Return clients matching a specific status."""
        return [
            client
            for client in self.clients.values()
            if client.status == status
        ]

    @property
    def total_clients(self) -> int:
        return len(self.clients)

    @property
    def connected_count(self) -> int:
        return len(self.get_clients_by_status(ClientStatus.CONNECTED))

    @property
    def available_count(self) -> int:
        return len(self.get_clients_by_status(ClientStatus.OFFLINE))

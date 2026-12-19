
from enum import Enum
from datetime import datetime, timezone

from pydantic import BaseModel, Field, ConfigDict


class ClientStatus(str, Enum):
    OFFLINE = "offline"
    MANUAL = "manual"
    INITIALIZING = "initializing"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"


class MinecraftClient(BaseModel):
    """Represents an individual Minecraft client."""

    model_config = ConfigDict(validate_assignment=True)

    client_id: str
    status: ClientStatus = ClientStatus.OFFLINE

    team_id: str | None = None

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    last_heartbeat: datetime | None = None

    error_message: str | None = None

    def set_status(self, status: ClientStatus) -> None:
        """Update the client's current status."""
        self.status = status

        if status != ClientStatus.ERROR:
            self.error_message = None

    def heartbeat(self) -> None:
        """Record that the client is still active."""
        self.last_heartbeat = datetime.now(timezone.utc)

    def set_error(self, message: str) -> None:
        """Mark the client as having encountered an error."""
        self.status = ClientStatus.ERROR
        self.error_message = message

    @property
    def is_connected(self) -> bool:
        return self.status == ClientStatus.CONNECTED

    @property
    def is_available(self) -> bool:
        return self.status == ClientStatus.OFFLINE

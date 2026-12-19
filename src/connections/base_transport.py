
from abc import ABC, abstractmethod
from typing import Awaitable, Callable


DisconnectCallback = Callable[[str, str], Awaitable[None]]


class BaseTransport(ABC):
    """Base interface for client transport implementations."""

    def set_disconnect_callback(
        self,
        callback: DisconnectCallback,
    ) -> None:
        """Register a callback for unexpected disconnections."""
        self._disconnect_callback = callback

    @abstractmethod
    async def connect(self, client_id: str) -> bool:
        ...

    @abstractmethod
    async def disconnect(self, client_id: str) -> None:
        ...

    @abstractmethod
    def is_connected(self, client_id: str) -> bool:
        ...

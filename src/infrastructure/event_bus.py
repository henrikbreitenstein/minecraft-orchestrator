
import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Awaitable, Callable


class EventType(str, Enum):
    CLIENT_CREATED = "client_created"
    CLIENT_CONNECTED = "client_connected"
    CLIENT_DISCONNECTED = "client_disconnected"
    CLIENT_ERROR = "client_error"

    TEAM_CREATED = "team_created"
    TEAM_ASSIGNED = "team_assigned"

    LOBBY_VERIFIED = "lobby_verified"

    APPLICATION_STARTED = "application_started"
    APPLICATION_READY = "application_ready"
    APPLICATION_ERROR = "application_error"
    APPLICATION_STOPPED = "application_stopped"


@dataclass(frozen=True)
class Event:
    """Represents an event published by the application."""

    event_type: EventType
    data: dict = field(default_factory=dict)
    timestamp: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


EventHandler = Callable[[Event], Awaitable[None]]


class EventBus:
    """Asynchronous event dispatcher."""

    def __init__(self):
        self._subscribers: dict[
            EventType, list[EventHandler]
        ] = {}

    def subscribe(
        self,
        event_type: EventType,
        handler: EventHandler,
    ) -> None:
        """Register an event handler."""

        handlers = self._subscribers.setdefault(event_type, [])

        if handler not in handlers:
            handlers.append(handler)

    def unsubscribe(
        self,
        event_type: EventType,
        handler: EventHandler,
    ) -> None:
        """Remove an event handler."""

        handlers = self._subscribers.get(event_type, [])

        if handler in handlers:
            handlers.remove(handler)

        if not handlers:
            self._subscribers.pop(event_type, None)

    async def publish(
        self,
        event_type: EventType,
        data: dict | None = None,
    ) -> int:
        """Publish an event to all registered handlers.

        Returns the number of handlers successfully executed.
        Handler exceptions propagate to the publisher.
        """

        event = Event(
            event_type=event_type,
            data=data or {},
        )

        handlers = tuple(
            self._subscribers.get(event_type, [])
        )

        executed = 0

        for handler in handlers:
            await handler(event)
            executed += 1

        return executed

    def subscriber_count(
        self,
        event_type: EventType,
    ) -> int:
        """Return the number of subscribers for an event."""

        return len(self._subscribers.get(event_type, []))

    def clear(self) -> None:
        """Remove all event subscriptions."""

        self._subscribers.clear()

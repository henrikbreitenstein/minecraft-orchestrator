
import asyncio
import pytest

from src.infrastructure.event_bus import EventBus, EventType


def test_subscribe_and_publish():
    async def run_test():
        bus = EventBus()
        received_events = []

        async def handler(event):
            received_events.append(event)

        bus.subscribe(EventType.CLIENT_CREATED, handler)

        count = await bus.publish(
            EventType.CLIENT_CREATED,
            {"client_id": "bot_01"},
        )

        assert count == 1
        assert len(received_events) == 1
        assert received_events[0].data["client_id"] == "bot_01"

    asyncio.run(run_test())


def test_multiple_subscribers():
    async def run_test():
        bus = EventBus()
        results = []

        async def handler_one(event):
            results.append("handler_one")

        async def handler_two(event):
            results.append("handler_two")

        bus.subscribe(EventType.CLIENT_CREATED, handler_one)
        bus.subscribe(EventType.CLIENT_CREATED, handler_two)

        count = await bus.publish(EventType.CLIENT_CREATED)

        assert count == 2
        assert results == ["handler_one", "handler_two"]

    asyncio.run(run_test())


def test_duplicate_subscription():
    bus = EventBus()

    async def handler(event):
        pass

    bus.subscribe(EventType.CLIENT_CREATED, handler)
    bus.subscribe(EventType.CLIENT_CREATED, handler)

    assert bus.subscriber_count(EventType.CLIENT_CREATED) == 1


def test_unsubscribe():
    async def run_test():
        bus = EventBus()
        results = []

        async def handler(event):
            results.append(event)

        bus.subscribe(EventType.CLIENT_CREATED, handler)
        bus.unsubscribe(EventType.CLIENT_CREATED, handler)

        count = await bus.publish(EventType.CLIENT_CREATED)

        assert count == 0
        assert results == []

    asyncio.run(run_test())


def test_no_subscribers():
    async def run_test():
        bus = EventBus()

        count = await bus.publish(EventType.CLIENT_CREATED)

        assert count == 0

    asyncio.run(run_test())


def test_clear_subscriptions():
    bus = EventBus()

    async def handler(event):
        pass

    bus.subscribe(EventType.CLIENT_CREATED, handler)
    bus.subscribe(EventType.CLIENT_CONNECTED, handler)

    bus.clear()

    assert bus.subscriber_count(EventType.CLIENT_CREATED) == 0
    assert bus.subscriber_count(EventType.CLIENT_CONNECTED) == 0


def test_event_timestamp():
    async def run_test():
        bus = EventBus()
        received_events = []

        async def handler(event):
            received_events.append(event)

        bus.subscribe(EventType.CLIENT_CREATED, handler)
        await bus.publish(EventType.CLIENT_CREATED)

        assert received_events[0].timestamp is not None

    asyncio.run(run_test())


def test_event_data():
    async def run_test():
        bus = EventBus()
        received_events = []

        async def handler(event):
            received_events.append(event)

        bus.subscribe(EventType.CLIENT_CONNECTED, handler)

        await bus.publish(
            EventType.CLIENT_CONNECTED,
            {
                "client_id": "bot_01",
                "server": "test-server",
            },
        )

        event = received_events[0]

        assert event.data["client_id"] == "bot_01"
        assert event.data["server"] == "test-server"

    asyncio.run(run_test())


def test_handler_exception_propagates():
    async def run_test():
        bus = EventBus()

        async def failing_handler(event):
            raise RuntimeError("Handler failed")

        bus.subscribe(EventType.CLIENT_CREATED, failing_handler)

        with pytest.raises(RuntimeError, match="Handler failed"):
            await bus.publish(EventType.CLIENT_CREATED)

    asyncio.run(run_test())

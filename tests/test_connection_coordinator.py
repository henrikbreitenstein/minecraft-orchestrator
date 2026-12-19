

import asyncio

import pytest

from src.clients.client import ClientStatus
from src.clients.client_manager import ClientManager
from src.clients.lifecycle import ClientLifecycle
from src.connections.base_transport import BaseTransport
from src.connections.connection_manager import ConnectionManager
from src.connections.connection_coordinator import ConnectionCoordinator
from src.connections.mock_transport import MockTransport


def create_setup(
    client_count=4,
    max_concurrency=2,
    max_retries=2,
    retry_delay=0,
    transport_factory=None,
):
    client_manager = ClientManager()

    for index in range(1, client_count + 1):
        client_manager.create_client(f"bot_{index:02}")

    lifecycle = ClientLifecycle(client_manager)

    connection_manager = ConnectionManager(
        client_manager=client_manager,
        lifecycle=lifecycle,
        transport_factory=transport_factory or (lambda: MockTransport()),
    )

    coordinator = ConnectionCoordinator(
        client_manager=client_manager,
        connection_manager=connection_manager,
        max_concurrency=max_concurrency,
        max_retries=max_retries,
        retry_delay=retry_delay,
    )

    return client_manager, connection_manager, coordinator


@pytest.mark.asyncio
async def test_connect_all_clients():
    manager, connections, coordinator = create_setup()

    results = await coordinator.connect_all()

    assert len(results) == 4
    assert all(result.success for result in results)
    assert all(result.attempts == 1 for result in results)
    assert connections.connected_count == 4

    for client in manager.get_all_clients():
        assert client.status == ClientStatus.CONNECTED


@pytest.mark.asyncio
async def test_connect_selected_clients():
    _, connections, coordinator = create_setup()

    results = await coordinator.connect_all(["bot_01", "bot_03"])

    assert len(results) == 2
    assert all(result.success for result in results)
    assert connections.connected_count == 2


@pytest.mark.asyncio
async def test_connection_failure():
    manager, _, coordinator = create_setup(
        transport_factory=lambda: MockTransport(
            failing_clients={"bot_01"}
        ),
        max_retries=1,
    )

    results = await coordinator.connect_all(["bot_01"])

    assert len(results) == 1
    assert not results[0].success
    assert results[0].attempts == 2
    assert manager.get_client("bot_01").status == ClientStatus.ERROR


@pytest.mark.asyncio
async def test_successful_retry():
    attempts = {"bot_01": 0}

    class FlakyTransport(BaseTransport):
        async def connect(self, client_id):
            attempts[client_id] += 1

            if attempts[client_id] == 1:
                raise ConnectionError("Temporary failure.")

            return True

        async def disconnect(self, client_id):
            pass

        def is_connected(self, client_id):
            return attempts[client_id] >= 2

    manager, _, coordinator = create_setup(
        client_count=1,
        max_retries=2,
        transport_factory=FlakyTransport,
    )

    results = await coordinator.connect_all()

    assert results[0].success
    assert results[0].attempts == 2
    assert manager.get_client("bot_01").status == ClientStatus.CONNECTED


@pytest.mark.asyncio
async def test_concurrency_limit():
    state = {"active": 0, "maximum": 0}
    connected = set()

    class TrackingTransport(BaseTransport):
        async def connect(self, client_id):
            state["active"] += 1
            state["maximum"] = max(
                state["maximum"],
                state["active"],
            )

            try:
                await asyncio.sleep(0.03)
                connected.add(client_id)
                return True
            finally:
                state["active"] -= 1

        async def disconnect(self, client_id):
            connected.discard(client_id)

        def is_connected(self, client_id):
            return client_id in connected

    _, _, coordinator = create_setup(
        client_count=6,
        max_concurrency=2,
        transport_factory=TrackingTransport,
    )

    results = await coordinator.connect_all()

    assert all(result.success for result in results)
    assert state["maximum"] == 2


@pytest.mark.asyncio
async def test_duplicate_client_ids_rejected():
    _, _, coordinator = create_setup()

    with pytest.raises(ValueError):
        await coordinator.connect_all(["bot_01", "bot_01"])


@pytest.mark.asyncio
async def test_unknown_client_rejected():
    _, _, coordinator = create_setup()

    with pytest.raises(ValueError):
        await coordinator.connect_all(["unknown_bot"])


@pytest.mark.asyncio
async def test_shutdown_disconnects_all():
    manager, connections, coordinator = create_setup()

    await coordinator.connect_all()

    assert connections.connected_count == 4

    await coordinator.shutdown()

    assert connections.connected_count == 0

    for client in manager.get_all_clients():
        assert client.status == ClientStatus.DISCONNECTED


def test_invalid_configuration():
    manager, connections, _ = create_setup()

    with pytest.raises(ValueError):
        ConnectionCoordinator(manager, connections, max_concurrency=0)

    with pytest.raises(ValueError):
        ConnectionCoordinator(manager, connections, max_retries=-1)

    with pytest.raises(ValueError):
        ConnectionCoordinator(manager, connections, retry_delay=-1)

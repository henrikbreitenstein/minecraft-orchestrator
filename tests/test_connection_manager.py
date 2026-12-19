
import pytest

from src.clients.client import ClientStatus
from src.clients.client_manager import ClientManager
from src.clients.lifecycle import ClientLifecycle
from src.connections.connection_manager import ConnectionManager
from src.connections.mock_transport import MockTransport


@pytest.fixture
def setup_connections():
    client_manager = ClientManager()
    client_manager.create_client("bot_01")
    client_manager.create_client("bot_02")

    lifecycle = ClientLifecycle(client_manager)

    connection_manager = ConnectionManager(
        client_manager=client_manager,
        lifecycle=lifecycle,
        transport_factory=lambda: MockTransport(),
    )

    return client_manager, connection_manager


@pytest.mark.asyncio
async def test_connect_client(setup_connections):
    client_manager, manager = setup_connections

    result = await manager.connect_client("bot_01")

    client = client_manager.get_client("bot_01")

    assert result is True
    assert client.status == ClientStatus.CONNECTED
    assert manager.is_connected("bot_01")


@pytest.mark.asyncio
async def test_disconnect_client(setup_connections):
    client_manager, manager = setup_connections

    await manager.connect_client("bot_01")
    await manager.disconnect_client("bot_01")

    client = client_manager.get_client("bot_01")

    assert client.status == ClientStatus.DISCONNECTED
    assert not manager.is_connected("bot_01")


@pytest.mark.asyncio
async def test_connection_failure():
    client_manager = ClientManager()
    client_manager.create_client("bot_01")

    lifecycle = ClientLifecycle(client_manager)

    manager = ConnectionManager(
        client_manager=client_manager,
        lifecycle=lifecycle,
        transport_factory=lambda: MockTransport(
            failing_clients={"bot_01"}
        ),
    )

    result = await manager.connect_client("bot_01")

    client = client_manager.get_client("bot_01")

    assert result is False
    assert client.status == ClientStatus.ERROR
    assert client.error_message is not None
    assert not manager.is_connected("bot_01")


@pytest.mark.asyncio
async def test_disconnect_all(setup_connections):
    client_manager, manager = setup_connections

    await manager.connect_client("bot_01")
    await manager.connect_client("bot_02")

    assert manager.connected_count == 2

    await manager.disconnect_all()

    assert manager.connected_count == 0

    for client in client_manager.get_all_clients():
        assert client.status == ClientStatus.DISCONNECTED


@pytest.mark.asyncio
async def test_unknown_client(setup_connections):
    _, manager = setup_connections

    with pytest.raises(ValueError):
        await manager.connect_client("unknown_bot")


@pytest.mark.asyncio
async def test_cannot_connect_already_connected_client(setup_connections):
    _, manager = setup_connections

    await manager.connect_client("bot_01")

    with pytest.raises(RuntimeError):
        await manager.connect_client("bot_01")


@pytest.mark.asyncio
async def test_disconnect_unconnected_client(setup_connections):
    client_manager, manager = setup_connections

    await manager.disconnect_client("bot_01")

    client = client_manager.get_client("bot_01")

    assert client.status == ClientStatus.OFFLINE


def test_connected_count(setup_connections):
    _, manager = setup_connections

    assert manager.connected_count == 0

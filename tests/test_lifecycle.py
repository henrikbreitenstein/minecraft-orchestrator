

import pytest

from src.clients.client import ClientStatus
from src.clients.client_manager import ClientManager
from src.clients.lifecycle import ClientLifecycle


@pytest.fixture
def lifecycle():
    manager = ClientManager()

    manager.create_client("bot_01")
    manager.create_client("bot_02")

    return ClientLifecycle(manager)


@pytest.mark.asyncio
async def test_start_client(lifecycle):
    await lifecycle.start_client("bot_01")

    client = lifecycle.client_manager.get_client("bot_01")

    assert client.status == ClientStatus.CONNECTING


@pytest.mark.asyncio
async def test_mark_connected(lifecycle):
    await lifecycle.start_client("bot_01")
    await lifecycle.mark_connected("bot_01")

    client = lifecycle.client_manager.get_client("bot_01")

    assert client.status == ClientStatus.CONNECTED
    assert client.is_connected


@pytest.mark.asyncio
async def test_record_heartbeat(lifecycle):
    await lifecycle.start_client("bot_01")
    await lifecycle.mark_connected("bot_01")

    client = lifecycle.client_manager.get_client("bot_01")
    previous_heartbeat = client.last_heartbeat

    await lifecycle.record_heartbeat("bot_01")

    assert client.last_heartbeat >= previous_heartbeat


@pytest.mark.asyncio
async def test_disconnect_client(lifecycle):
    await lifecycle.start_client("bot_01")
    await lifecycle.mark_connected("bot_01")

    await lifecycle.disconnect_client("bot_01")

    client = lifecycle.client_manager.get_client("bot_01")

    assert client.status == ClientStatus.DISCONNECTED


@pytest.mark.asyncio
async def test_stop_all(lifecycle):
    await lifecycle.start_client("bot_01")
    await lifecycle.mark_connected("bot_01")

    await lifecycle.start_client("bot_02")

    await lifecycle.stop_all()

    for client in lifecycle.client_manager.get_all_clients():
        assert client.status == ClientStatus.DISCONNECTED


@pytest.mark.asyncio
async def test_cannot_start_connected_client(lifecycle):
    await lifecycle.start_client("bot_01")
    await lifecycle.mark_connected("bot_01")

    with pytest.raises(RuntimeError):
        await lifecycle.start_client("bot_01")


@pytest.mark.asyncio
async def test_cannot_mark_offline_client_connected(lifecycle):
    with pytest.raises(RuntimeError):
        await lifecycle.mark_connected("bot_01")


@pytest.mark.asyncio
async def test_cannot_heartbeat_disconnected_client(lifecycle):
    with pytest.raises(RuntimeError):
        await lifecycle.record_heartbeat("bot_01")


@pytest.mark.asyncio
async def test_unknown_client(lifecycle):
    with pytest.raises(ValueError):
        await lifecycle.start_client("unknown_bot")

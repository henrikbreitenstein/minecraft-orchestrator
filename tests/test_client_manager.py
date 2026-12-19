

import pytest

from src.clients.client import MinecraftClient, ClientStatus
from src.clients.client_manager import ClientManager


@pytest.fixture
def manager():
    return ClientManager()


def test_create_client(manager):
    client = manager.create_client("bot_01")

    assert client.client_id == "bot_01"
    assert manager.total_clients == 1


def test_register_duplicate_client(manager):
    manager.create_client("bot_01")

    with pytest.raises(ValueError):
        manager.create_client("bot_01")


def test_get_client(manager):
    client = manager.create_client("bot_01")

    assert manager.get_client("bot_01") is client


def test_get_nonexistent_client(manager):
    with pytest.raises(KeyError):
        manager.get_client("bot_99")


def test_remove_client(manager):
    manager.create_client("bot_01")
    manager.remove_client("bot_01")

    assert manager.total_clients == 0


def test_status_tracking(manager):
    manager.create_client("bot_01")
    manager.create_client("bot_02")

    manager.get_client("bot_01").set_status(
        ClientStatus.CONNECTED
    )

    assert manager.connected_count == 1
    assert manager.available_count == 1


def test_create_sixteen_clients(manager):
    for i in range(1, 17):
        manager.create_client(f"bot_{i:02d}")

    assert manager.total_clients == 16
    assert manager.available_count == 16
    assert manager.connected_count == 0

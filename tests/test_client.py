
from src.clients.client import MinecraftClient, ClientStatus


def test_client_initialization():
    client = MinecraftClient(client_id="bot_01")

    assert client.client_id == "bot_01"
    assert client.status == ClientStatus.OFFLINE
    assert client.team_id is None


def test_client_status_update():
    client = MinecraftClient(client_id="bot_01")

    client.set_status(ClientStatus.CONNECTED)

    assert client.is_connected


def test_client_heartbeat():
    client = MinecraftClient(client_id="bot_01")

    client.heartbeat()

    assert client.last_heartbeat is not None


def test_client_error():
    client = MinecraftClient(client_id="bot_01")

    client.set_error("Connection failed")

    assert client.status == ClientStatus.ERROR
    assert client.error_message == "Connection failed"


def test_client_availability():
    client = MinecraftClient(client_id="bot_01")

    assert client.is_available

    client.set_status(ClientStatus.CONNECTED)

    assert not client.is_available

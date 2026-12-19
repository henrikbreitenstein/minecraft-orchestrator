
import asyncio

import pytest

from src.connections.mineflayer_transport import MineflayerTransport


class FakeProcess:
    instances = []
    next_event = "spawn"

    @property
    def is_running(self) -> bool:
        return True

    def __init__(self, **kwargs):
        self.username = kwargs["username"]
        self.running = False
        self.stopped = False
        self.events = asyncio.Queue()

        self.events.put_nowait({
            "type": self.next_event
        })

        FakeProcess.instances.append(self)

    async def start(self):
        self.running = True

    async def wait_for_event(self, event_types, timeout=30):
        event = await asyncio.wait_for(
            self.events.get(),
            timeout=timeout,
        )

        return event

    async def stop(self):
        self.running = False
        self.stopped = True


@pytest.fixture(autouse=True)
def reset_fake_process(monkeypatch):
    from src.connections import mineflayer_transport

    FakeProcess.instances.clear()
    FakeProcess.next_event = "spawn"

    monkeypatch.setattr(
        mineflayer_transport,
        "MineflayerProcess",
        FakeProcess,
    )


@pytest.fixture
def transport():
    return MineflayerTransport(
        accounts={
            "bot_01": "test@example.com"
        }
    )


@pytest.mark.asyncio
async def test_connect_success(transport):
    result = await transport.connect("bot_01")

    assert result is True
    assert transport.is_connected("bot_01")


@pytest.mark.asyncio
async def test_connect_uses_configured_account(transport):
    await transport.connect("bot_01")

    process = FakeProcess.instances[0]

    assert process.username == "test@example.com"


@pytest.mark.asyncio
async def test_connect_rejects_unknown_client(transport):
    with pytest.raises(ValueError):
        await transport.connect("unknown")


@pytest.mark.asyncio
async def test_connect_handles_error(transport):
    FakeProcess.next_event = "error"

    result = await transport.connect("bot_01")

    assert result is False
    assert not transport.is_connected("bot_01")
    assert FakeProcess.instances[0].stopped


@pytest.mark.asyncio
async def test_connect_handles_kick(transport):
    FakeProcess.next_event = "kicked"

    result = await transport.connect("bot_01")

    assert result is False
    assert not transport.is_connected("bot_01")


@pytest.mark.asyncio
async def test_disconnect(transport):
    await transport.connect("bot_01")

    await transport.disconnect("bot_01")

    assert not transport.is_connected("bot_01")
    assert FakeProcess.instances[0].stopped


@pytest.mark.asyncio
async def test_disconnect_unknown_client(transport):
    await transport.disconnect("unknown")

    assert not transport.is_connected("unknown")


@pytest.mark.asyncio
async def test_disconnect_all(transport):
    await transport.connect("bot_01")

    await transport.disconnect_all()

    assert not transport.is_connected("bot_01")
    assert FakeProcess.instances[0].stopped


@pytest.mark.asyncio
async def test_duplicate_connect_does_not_start_another_process(transport):
    await transport.connect("bot_01")
    await transport.connect("bot_01")

    assert len(FakeProcess.instances) == 1


@pytest.mark.asyncio
async def test_connect_timeout(transport):
    async def timeout(*args, **kwargs):
        raise TimeoutError("Connection timed out.")

    FakeProcess.wait_for_event = timeout

    result = await transport.connect("bot_01")

    assert result is False
    assert not transport.is_connected("bot_01")
    assert FakeProcess.instances[0].stopped

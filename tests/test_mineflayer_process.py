
import asyncio
import json

import pytest

from src.connections.mineflayer_process import MineflayerProcess


@pytest.fixture
def fake_client(tmp_path):
    script = tmp_path / "bot.js"

    script.write_text(
        """
const readline = require('readline');

console.log(JSON.stringify({
    type: 'login',
    username: process.env.MC_USERNAME
}));

console.log(JSON.stringify({
    type: 'spawn',
    username: process.env.MC_USERNAME
}));

const input = readline.createInterface({
    input: process.stdin,
    terminal: false
});

input.on('line', line => {
    const command = JSON.parse(line);

    if (command.command === 'disconnect') {
        console.log(JSON.stringify({
            type: 'disconnected'
        }));
        process.exit(0);
    }
});
""",
        encoding="utf-8",
    )

    return tmp_path


@pytest.mark.asyncio
async def test_process_starts(fake_client):
    client = MineflayerProcess(
        username="test@example.com",
        client_dir=fake_client,
    )

    await client.start()

    assert client.is_running

    await client.stop()

    assert not client.is_running


@pytest.mark.asyncio
async def test_process_receives_login_event(fake_client):
    client = MineflayerProcess(
        username="test@example.com",
        client_dir=fake_client,
    )

    await client.start()

    event = await client.wait_for_event("login")

    assert event["type"] == "login"
    assert event["username"] == "test@example.com"

    await client.stop()


@pytest.mark.asyncio
async def test_process_receives_spawn_event(fake_client):
    client = MineflayerProcess(
        username="test@example.com",
        client_dir=fake_client,
    )

    await client.start()

    event = await client.wait_for_event("spawn")

    assert event["type"] == "spawn"

    await client.stop()


@pytest.mark.asyncio
async def test_process_preserves_unmatched_events(fake_client):
    client = MineflayerProcess(
        username="test@example.com",
        client_dir=fake_client,
    )

    await client.start()

    spawn = await client.wait_for_event("spawn")
    login = await client.wait_for_event("login")

    assert spawn["type"] == "spawn"
    assert login["type"] == "login"

    await client.stop()


@pytest.mark.asyncio
async def test_process_stops_cleanly(fake_client):
    client = MineflayerProcess(
        username="test@example.com",
        client_dir=fake_client,
    )

    await client.start()
    await client.stop()

    assert not client.is_running


@pytest.mark.asyncio
async def test_process_rejects_duplicate_start(fake_client):
    client = MineflayerProcess(
        username="test@example.com",
        client_dir=fake_client,
    )

    await client.start()

    with pytest.raises(RuntimeError):
        await client.start()

    await client.stop()


@pytest.mark.asyncio
async def test_process_rejects_missing_script(tmp_path):
    client = MineflayerProcess(
        username="test@example.com",
        client_dir=tmp_path,
    )

    with pytest.raises(FileNotFoundError):
        await client.start()


@pytest.mark.asyncio
async def test_process_wait_times_out(fake_client):
    client = MineflayerProcess(
        username="test@example.com",
        client_dir=fake_client,
    )

    await client.start()

    with pytest.raises(TimeoutError):
        await client.wait_for_event("unknown_event", timeout=0.1)

    await client.stop()

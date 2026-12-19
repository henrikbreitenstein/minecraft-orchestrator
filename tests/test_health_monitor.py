

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from src.clients.client import ClientStatus
from src.clients.client_manager import ClientManager
from src.clients.lifecycle import ClientLifecycle
from src.monitoring.health_monitor import HealthMonitor


@pytest.fixture
def setup_monitor():
    manager = ClientManager()
    manager.create_client("bot_01")
    manager.create_client("bot_02")

    lifecycle = ClientLifecycle(manager)

    monitor = HealthMonitor(
        client_manager=manager,
        heartbeat_interval=0.05,
        connection_timeout=0.1,
    )

    return manager, lifecycle, monitor


@pytest.mark.asyncio
async def test_healthy_client_is_not_marked_as_error(setup_monitor):
    manager, lifecycle, monitor = setup_monitor

    await lifecycle.start_client("bot_01")
    await lifecycle.mark_connected("bot_01")

    unhealthy = await monitor.check_clients()

    client = manager.get_client("bot_01")

    assert unhealthy == []
    assert client.status == ClientStatus.CONNECTED


@pytest.mark.asyncio
async def test_stale_client_is_marked_as_error(setup_monitor):
    manager, lifecycle, monitor = setup_monitor

    await lifecycle.start_client("bot_01")
    await lifecycle.mark_connected("bot_01")

    client = manager.get_client("bot_01")
    client.last_heartbeat = datetime.now(timezone.utc) - timedelta(seconds=10)

    unhealthy = await monitor.check_clients()

    assert unhealthy == ["bot_01"]
    assert client.status == ClientStatus.ERROR
    assert client.error_message is not None


@pytest.mark.asyncio
async def test_offline_client_is_ignored(setup_monitor):
    manager, _, monitor = setup_monitor

    unhealthy = await monitor.check_clients()

    assert unhealthy == []
    assert manager.get_client("bot_01").status == ClientStatus.OFFLINE


@pytest.mark.asyncio
async def test_heartbeat_prevents_timeout(setup_monitor):
    manager, lifecycle, monitor = setup_monitor

    await lifecycle.start_client("bot_01")
    await lifecycle.mark_connected("bot_01")

    client = manager.get_client("bot_01")
    client.last_heartbeat = datetime.now(timezone.utc)

    unhealthy = await monitor.check_clients()

    assert unhealthy == []
    assert client.status == ClientStatus.CONNECTED


@pytest.mark.asyncio
async def test_monitor_runs_and_stops(setup_monitor):
    _, _, monitor = setup_monitor

    task = monitor.start()

    assert monitor.is_running

    await asyncio.sleep(0.02)
    await monitor.stop()

    assert not monitor.is_running
    assert task.done()


@pytest.mark.asyncio
async def test_monitor_cannot_start_twice(setup_monitor):
    _, _, monitor = setup_monitor

    monitor.start()

    try:
        with pytest.raises(RuntimeError):
            monitor.start()
    finally:
        await monitor.stop()


def test_invalid_monitor_intervals():
    manager = ClientManager()

    with pytest.raises(ValueError):
        HealthMonitor(manager, heartbeat_interval=0)

    with pytest.raises(ValueError):
        HealthMonitor(manager, connection_timeout=0)

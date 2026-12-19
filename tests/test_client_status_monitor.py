import asyncio
import logging

import pytest

from src.monitoring.client_status_monitor import ClientStatusMonitor
from datetime import datetime, timezone, timedelta

from src.clients.client import ClientStatus
from src.clients.client_manager import ClientManager
from src.monitoring.client_status_monitor import ClientStatusMonitor


def create_manager():
    manager = ClientManager()

    for client_id in ["bot_01", "bot_02", "bot_03"]:
        manager.create_client(client_id)

    return manager


def test_snapshot_counts_all_clients():
    manager = create_manager()
    monitor = ClientStatusMonitor(manager)

    snapshot = monitor.get_snapshot()

    assert snapshot.total_clients == 3
    assert snapshot.available_clients == 3
    assert snapshot.connected_clients == 0
    assert snapshot.error_clients == 0


def test_snapshot_counts_client_statuses():
    manager = create_manager()

    manager.get_client("bot_01").set_status(ClientStatus.CONNECTED)
    manager.get_client("bot_02").set_status(ClientStatus.ERROR)
    manager.get_client("bot_03").set_status(ClientStatus.DISCONNECTED)

    snapshot = ClientStatusMonitor(manager).get_snapshot()

    assert snapshot.connected_clients == 1
    assert snapshot.error_clients == 1
    assert snapshot.disconnected_clients == 1
    assert snapshot.available_clients == 0


def test_snapshot_includes_team_assignments():
    manager = create_manager()
    manager.get_client("bot_01").team_id = "team_01"

    snapshot = ClientStatusMonitor(manager).get_snapshot()

    bot = next(
        client for client in snapshot.clients
        if client.client_id == "bot_01"
        
    )

    assert bot.team_id == "team_01"


def test_snapshot_includes_heartbeat_age():
    manager = create_manager()
    client = manager.get_client("bot_01")

    client.set_status(ClientStatus.CONNECTED)
    client.last_heartbeat = datetime.now(timezone.utc) - timedelta(seconds=10)

    snapshot = ClientStatusMonitor(manager).get_snapshot()

    bot = next(
        client for client in snapshot.clients
        if client.client_id == "bot_01"
    )

    assert bot.heartbeat_age_seconds is not None
    assert bot.heartbeat_age_seconds >= 10


def test_snapshot_includes_error_message():
    manager = create_manager()
    client = manager.get_client("bot_01")

    client.set_error("Connection failed")

    snapshot = ClientStatusMonitor(manager).get_snapshot()

    bot = next(
        client for client in snapshot.clients
        if client.client_id == "bot_01"
    )

    assert bot.status == ClientStatus.ERROR.value
    assert bot.error_message == "Connection failed"


def test_snapshot_handles_missing_heartbeat():
    manager = create_manager()

    snapshot = ClientStatusMonitor(manager).get_snapshot()

    bot = next(
        client for client in snapshot.clients
        if client.client_id == "bot_01"
    )

    assert bot.last_heartbeat is None
    assert bot.heartbeat_age_seconds is None


def test_snapshot_contains_all_status_counts():
    manager = create_manager()

    snapshot = ClientStatusMonitor(manager).get_snapshot()

    for status in ClientStatus:
        assert status.value in snapshot.status_counts

    assert sum(snapshot.status_counts.values()) == 3

def test_format_report_contains_client_information():
    manager = create_manager()
    manager.get_client("bot_01").team_id = "team_01"

    monitor = ClientStatusMonitor(manager)
    report = monitor.format_report()

    assert "Total clients: 3" in report
    assert "bot_01" in report
    assert "team_01" in report
    assert "offline" in report


def test_format_report_contains_error_message():
    manager = create_manager()
    manager.get_client("bot_01").set_error("Connection failed")

    monitor = ClientStatusMonitor(manager)
    report = monitor.format_report()

    assert "Connection failed" in report


def test_monitor_rejects_invalid_interval():
    manager = create_manager()

    with pytest.raises(ValueError):
        ClientStatusMonitor(manager, interval=0)


@pytest.mark.asyncio
async def test_monitor_starts_and_stops():
    manager = create_manager()
    monitor = ClientStatusMonitor(manager, interval=0.05)

    monitor.start()

    assert monitor.is_running

    await monitor.stop()

    assert not monitor.is_running


@pytest.mark.asyncio
async def test_monitor_rejects_duplicate_start():
    manager = create_manager()
    monitor = ClientStatusMonitor(manager)

    monitor.start()

    with pytest.raises(RuntimeError):
        monitor.start()

    await monitor.stop()


@pytest.mark.asyncio
async def test_monitor_logs_periodic_reports(caplog):
    manager = create_manager()
    logger = logging.getLogger("test_client_status_monitor")

    monitor = ClientStatusMonitor(
        manager,
        interval=0.05,
        logger=logger,
    )

    with caplog.at_level(logging.INFO, logger=logger.name):
        monitor.start()
        await asyncio.sleep(0.12)
        await monitor.stop()

    assert "CLIENT STATUS" in caplog.text
    assert "bot_01" in caplog.text

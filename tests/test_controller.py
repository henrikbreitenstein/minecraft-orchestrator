
import asyncio
import pytest

from src.orchestrator.controller import Orchestrator
from src.orchestrator.state_machine import ApplicationState


def test_orchestrator_initialization():
    orchestrator = Orchestrator()

    assert orchestrator.client_count == 16
    assert orchestrator.team_count == 4
    assert orchestrator.team_size == 4


def test_initialize_clients():
    orchestrator = Orchestrator()

    orchestrator.initialize_clients()

    assert orchestrator.client_manager.total_clients == 16


def test_assign_teams():
    orchestrator = Orchestrator()

    orchestrator.initialize_clients()
    orchestrator.assign_teams()

    assert orchestrator.team_manager.total_teams == 4
    assert orchestrator.team_manager.validate_teams(4)


def test_validate_configuration():
    orchestrator = Orchestrator()

    orchestrator.initialize_clients()
    orchestrator.assign_teams()

    assert orchestrator.validate_configuration()


def test_full_workflow():
    orchestrator = Orchestrator()

    asyncio.run(orchestrator.run())

    assert orchestrator.state_machine.current_state == (
        ApplicationState.READY
    )

    assert orchestrator.client_manager.total_clients == 16
    assert orchestrator.team_manager.total_teams == 4


def test_invalid_configuration():
    orchestrator = Orchestrator(
        client_count=15,
        team_count=4,
        team_size=4,
    )

    with pytest.raises(ValueError):
        asyncio.run(orchestrator.run())

    assert orchestrator.state_machine.current_state == (
        ApplicationState.ERROR
    )

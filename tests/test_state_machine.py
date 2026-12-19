

import pytest

from src.orchestrator.state_machine import (
    StateMachine,
    ApplicationState,
)


@pytest.fixture
def machine():
    return StateMachine()


def test_initial_state(machine):
    assert machine.current_state == ApplicationState.INITIALIZING


def test_valid_transition(machine):
    machine.transition(ApplicationState.CONNECTING)

    assert machine.current_state == ApplicationState.CONNECTING


def test_invalid_transition(machine):
    with pytest.raises(ValueError):
        machine.transition(ApplicationState.READY)


def test_complete_lifecycle(machine):
    states = [
        ApplicationState.CONNECTING,
        ApplicationState.GROUPING,
        ApplicationState.VERIFYING,
        ApplicationState.READY,
        ApplicationState.IN_GAME,
    ]

    for state in states:
        machine.transition(state)

    assert machine.current_state == ApplicationState.IN_GAME
    assert machine.is_ready


def test_error_transition(machine):
    machine.fail()

    assert machine.current_state == ApplicationState.ERROR
    assert not machine.is_running


def test_stop_transition(machine):
    machine.stop()

    assert machine.current_state == ApplicationState.STOPPED
    assert not machine.is_running


def test_error_can_be_stopped(machine):
    machine.fail()
    machine.stop()

    assert machine.current_state == ApplicationState.STOPPED


def test_cannot_transition_after_stop(machine):
    machine.stop()

    with pytest.raises(ValueError):
        machine.transition(ApplicationState.CONNECTING)


def test_transition_history(machine):
    machine.transition(ApplicationState.CONNECTING)
    machine.transition(ApplicationState.GROUPING)

    history = machine.get_history()

    assert len(history) == 2
    assert history[0].previous_state == ApplicationState.INITIALIZING
    assert history[0].new_state == ApplicationState.CONNECTING
    assert history[1].new_state == ApplicationState.GROUPING


def test_ready_state(machine):
    assert not machine.is_ready

    machine.transition(ApplicationState.CONNECTING)
    machine.transition(ApplicationState.GROUPING)
    machine.transition(ApplicationState.VERIFYING)
    machine.transition(ApplicationState.READY)

    assert machine.is_ready

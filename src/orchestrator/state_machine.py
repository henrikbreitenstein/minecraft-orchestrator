

from enum import Enum
from datetime import datetime, timezone

from pydantic import BaseModel


class ApplicationState(str, Enum):
    INITIALIZING = "initializing"
    CONNECTING = "connecting"
    GROUPING = "grouping"
    VERIFYING = "verifying"
    READY = "ready"
    IN_GAME = "in_game"
    STOPPED = "stopped"
    ERROR = "error"


class StateTransition(BaseModel):
    """Records an application state transition."""

    previous_state: ApplicationState
    new_state: ApplicationState
    timestamp: datetime


class StateMachine:
    """Controls the application's lifecycle."""

    

    TRANSITIONS = {
        ApplicationState.INITIALIZING: {
            ApplicationState.CONNECTING,
            ApplicationState.ERROR,
            ApplicationState.STOPPED,
        },
        ApplicationState.CONNECTING: {
            ApplicationState.GROUPING,
            ApplicationState.ERROR,
            ApplicationState.STOPPED,
        },
        ApplicationState.GROUPING: {
            ApplicationState.VERIFYING,
            ApplicationState.ERROR,
            ApplicationState.STOPPED,
        },
        ApplicationState.VERIFYING: {
            ApplicationState.READY,
            ApplicationState.ERROR,
            ApplicationState.STOPPED,
        },
        ApplicationState.READY: {
            ApplicationState.IN_GAME,
            ApplicationState.ERROR,
            ApplicationState.STOPPED,
        },
        ApplicationState.IN_GAME: {
            ApplicationState.ERROR,
            ApplicationState.STOPPED,
        },
        ApplicationState.STOPPED: set(),
        ApplicationState.ERROR: {
            ApplicationState.STOPPED,
        },
    }


    def __init__(self):
        self.current_state = ApplicationState.INITIALIZING
        self.history: list[StateTransition] = []

    def can_transition(self, new_state: ApplicationState) -> bool:
        """Check whether a state transition is permitted."""

        if self.current_state in {
            ApplicationState.STOPPED,
            ApplicationState.ERROR,
        }:
            return (
                self.current_state == ApplicationState.ERROR
                and new_state == ApplicationState.STOPPED
            )

        return new_state in self.TRANSITIONS[self.current_state]

    def transition(self, new_state: ApplicationState) -> None:
        """Transition to a new application state."""

        if not self.can_transition(new_state):
            raise ValueError(
                f"Invalid transition: "
                f"{self.current_state.value} -> {new_state.value}"
            )

        transition = StateTransition(
            previous_state=self.current_state,
            new_state=new_state,
            timestamp=datetime.now(timezone.utc),
        )

        self.history.append(transition)
        self.current_state = new_state

    def fail(self) -> None:
        """Move the application into an error state."""

        if self.current_state in {
            ApplicationState.STOPPED,
            ApplicationState.ERROR,
        }:
            raise ValueError("Application is already in a terminal state.")

        self.transition(ApplicationState.ERROR)

    def stop(self) -> None:
        """Stop the application."""

        self.transition(ApplicationState.STOPPED)

    @property
    def is_running(self) -> bool:
        return self.current_state not in {
            ApplicationState.STOPPED,
            ApplicationState.ERROR,
        }

    @property
    def is_ready(self) -> bool:
        return self.current_state in {
            ApplicationState.READY,
            ApplicationState.IN_GAME,
        }

    def get_history(self) -> list[StateTransition]:
        """Return the complete transition history."""

        return list(self.history)

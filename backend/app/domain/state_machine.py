"""The incident state machine, as an explicit transition table.

Every (state, event) pair that is allowed is listed. Anything else is rejected, not guessed.
`UNRESOLVED` is an addition to the original plan: it makes "recovery was not verified" and "there was
nothing safe to roll back to" a real, testable end state instead of an absence.
"""

from __future__ import annotations

from enum import StrEnum


class State(StrEnum):
    HEALTHY = "healthy"
    SUSPECT = "suspect"
    ROLLBACK = "rollback"
    VERIFYING = "verifying"
    RESOLVED = "resolved"
    UNRESOLVED = "unresolved"


class Event(StrEnum):
    BREACH = "breach"  # a window breached a threshold
    GOOD = "good"  # a window was healthy
    SUSTAINED_BREACH = "sustained_breach"  # N breaching windows in a row, or too many of the last few
    NO_SAFE_TARGET = "no_safe_target"  # sustained breach, but the stable version is the one failing
    CLEARED = "cleared"  # K good windows in a row while suspect
    ROLLED_BACK = "rolled_back"  # the router was switched back to the stable version
    VERIFIED = "verified"  # M good windows in a row after rollback
    VERIFY_TIMEOUT = "verify_timeout"  # recovery was not seen in time


TRANSITIONS: dict[tuple[State, Event], State] = {
    (State.HEALTHY, Event.GOOD): State.HEALTHY,
    (State.HEALTHY, Event.BREACH): State.SUSPECT,
    (State.SUSPECT, Event.BREACH): State.SUSPECT,
    (State.SUSPECT, Event.GOOD): State.SUSPECT,
    (State.SUSPECT, Event.SUSTAINED_BREACH): State.ROLLBACK,
    (State.SUSPECT, Event.NO_SAFE_TARGET): State.UNRESOLVED,  # nothing to roll back to
    (State.SUSPECT, Event.CLEARED): State.HEALTHY,
    (State.ROLLBACK, Event.ROLLED_BACK): State.VERIFYING,
    (State.VERIFYING, Event.BREACH): State.VERIFYING,
    (State.VERIFYING, Event.GOOD): State.VERIFYING,
    (State.VERIFYING, Event.VERIFIED): State.RESOLVED,
    (State.VERIFYING, Event.VERIFY_TIMEOUT): State.UNRESOLVED,
    (State.RESOLVED, Event.GOOD): State.RESOLVED,
    (State.RESOLVED, Event.BREACH): State.SUSPECT,  # a new incident starts
}


class IllegalTransition(Exception):
    def __init__(self, state: State, event: Event):
        super().__init__(f"Event '{event}' is not allowed while the state is '{state}'.")
        self.state = state
        self.event = event


def apply(state: State, event: Event) -> State:
    try:
        return TRANSITIONS[(state, event)]
    except KeyError:
        raise IllegalTransition(state, event) from None

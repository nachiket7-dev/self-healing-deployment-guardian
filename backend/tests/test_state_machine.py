from __future__ import annotations

import itertools

import pytest

from app.domain.state_machine import TRANSITIONS, Event, IllegalTransition, State, apply


@pytest.mark.parametrize(("pair", "expected"), list(TRANSITIONS.items()))
def test_every_listed_transition_goes_where_the_table_says(pair, expected):
    assert apply(*pair) == expected


DISALLOWED = [p for p in itertools.product(State, Event) if p not in TRANSITIONS]


@pytest.mark.parametrize(("state", "event"), DISALLOWED)
def test_every_unlisted_pair_is_rejected(state, event):
    with pytest.raises(IllegalTransition):
        apply(state, event)


def test_unresolved_is_terminal():
    assert not [p for p in TRANSITIONS if p[0] == State.UNRESOLVED]


def test_the_only_way_into_verifying_is_a_completed_rollback():
    into = {
        pair for pair, nxt in TRANSITIONS.items() if nxt == State.VERIFYING and pair[0] != State.VERIFYING
    }
    assert into == {(State.ROLLBACK, Event.ROLLED_BACK)}


def test_the_only_ways_to_unresolved_are_a_failed_recovery_and_nowhere_safe_to_go():
    into = {pair for pair, nxt in TRANSITIONS.items() if nxt == State.UNRESOLVED}
    assert into == {(State.VERIFYING, Event.VERIFY_TIMEOUT), (State.SUSPECT, Event.NO_SAFE_TARGET)}


def test_the_only_way_to_resolved_is_verification():
    into = {pair for pair, nxt in TRANSITIONS.items() if nxt == State.RESOLVED and pair[0] != State.RESOLVED}
    assert into == {(State.VERIFYING, Event.VERIFIED)}

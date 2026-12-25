"""Table-driven tests for the health policy and the guardian's sustained-breach rule."""

from __future__ import annotations

import pytest

from app.domain.guardian import Guardian
from app.domain.policy import Baseline, PolicyConfig, Window, compute_baseline, judge_window
from app.domain.state_machine import State

from .conftest import make_window


def w(requests=100, errors=0, p95=150.0) -> Window:
    return Window(0, "v2", 0.0, 5.0, requests, errors, 90.0, p95)


@pytest.mark.parametrize(
    ("window", "expected"),
    [
        (w(), "healthy"),
        (w(errors=1), "healthy"),
        (w(errors=5), "healthy"),  # exactly at the 5% limit is not above it
        (w(errors=6), "breach"),
        (w(p95=399), "healthy"),  # under the 400 ms floor
        (w(p95=401), "breach"),
        (w(requests=19), "no_data"),  # not enough requests to judge
        (w(requests=0), "no_data"),
        (w(requests=100, errors=20, p95=1000), "breach"),
    ],
)
def test_judge_window_table(window, expected, baseline, cfg):
    assert judge_window(window, baseline, cfg).status == expected


def test_floor_stops_a_tiny_baseline_from_flapping(cfg):
    tiny = Baseline(p95_ms=20.0, error_rate=0.0)
    assert judge_window(w(p95=300), tiny, cfg).status == "healthy"  # 15x baseline but under the floor


def test_large_baseline_scales_the_limit(cfg):
    slow = Baseline(p95_ms=500.0, error_rate=0.0)
    assert judge_window(w(p95=900), slow, cfg).status == "healthy"  # under 2x the baseline
    assert judge_window(w(p95=1100), slow, cfg).status == "breach"


def test_breach_reasons_say_what_was_crossed(baseline, cfg):
    verdict = judge_window(w(errors=10, p95=900), baseline, cfg)
    text = " ".join(verdict.reasons)
    assert "Error rate" in text and "p95 latency" in text


def test_baseline_uses_the_median_so_one_odd_window_cannot_skew_it():
    windows = [w(p95=100), w(p95=110), w(p95=120), w(p95=5000)]
    assert compute_baseline(windows).p95_ms == 115.0


def run_codes(codes: str, baseline, cfg, version: str = "v2"):
    """Feed windows to a guardian. As with the real router, v1 serves them after a rollback."""
    g = Guardian(cfg, baseline)
    decisions = []
    for i, c in enumerate(codes):
        d = g.observe(make_window(i, c, version))
        if d.action == "rollback":
            version = "v1"
            g.confirm_rollback(d, version)
        decisions.append(d)
    return g, decisions


@pytest.mark.parametrize(
    ("codes", "rolled_back_at", "final_state"),
    [
        ("GGGGGG", None, State.HEALTHY),
        ("BGGG", None, State.HEALTHY),  # one spike: suspect, then cleared by hysteresis
        ("BG", None, State.SUSPECT),  # one good window is not enough to clear
        ("BB", None, State.SUSPECT),  # two breaches are still below the sustained limit
        ("BBB", 2, State.VERIFYING),  # three in a row: rollback on the third
        ("BBGBB", None, State.SUSPECT),  # a good window resets the streak
        ("BGBGBGB", None, State.SUSPECT),  # four breaches in ten windows is still below the flapping limit
        ("BGBGBGBGB", 8, State.VERIFYING),  # the fifth breach within ten windows: rollback
        ("BBGBBGB", 6, State.VERIFYING),  # comes and goes, never three in a row
        ("BBGGBBGGB", 8, State.VERIFYING),  # clearing the suspect does not wipe the record
        ("BGGG" * 5, None, State.HEALTHY),  # one bad window in four stays under the limit
        ("BBGB" + "G" * 10 + "BB", None, State.SUSPECT),  # old breaches drop out of the record
        ("BBNB", 3, State.VERIFYING),  # no-data windows neither count nor reset a streak
    ],
)
def test_sustained_breach_rule(codes, rolled_back_at, final_state, baseline, cfg):
    g, decisions = run_codes(codes, baseline, cfg)
    rollback = [i for i, d in enumerate(decisions) if d.action == "rollback"]
    assert (rollback[0] if rollback else None) == rolled_back_at
    assert g.state == final_state


def test_one_spike_never_triggers_a_rollback(baseline, cfg):
    _, decisions = run_codes("GGBGGGG", baseline, cfg)
    assert all(d.action == "none" for d in decisions)


@pytest.mark.parametrize(
    ("after_rollback", "final_state"),
    [
        ("GGG", State.RESOLVED),  # three healthy windows in a row
        ("GGBGGG", State.RESOLVED),  # a breach resets the count, then three more good
        ("GG", State.VERIFYING),  # not yet
        ("GBGBGB", State.VERIFYING),  # never three in a row
        ("B" * 10, State.UNRESOLVED),  # timeout without recovery
        ("GGBGGBGGBG", State.UNRESOLVED),  # keeps almost recovering, never verifies
        ("N" * 10, State.UNRESOLVED),  # silence is not recovery
    ],
)
def test_recovery_is_verified_or_the_incident_stays_unresolved(after_rollback, final_state, baseline, cfg):
    g, _ = run_codes("BBB" + after_rollback, baseline, cfg)
    assert g.state == final_state


def test_windows_still_served_by_v2_never_verify_a_recovery(baseline, cfg):
    g, _ = run_codes("BBB", baseline, cfg)
    late = [g.observe(make_window(i, "G", "v2")) for i in range(3, 6)]
    assert g.state == State.VERIFYING
    assert all("v2" in d.reasons[-1] and "recovery" in d.reasons[-1] for d in late)
    for i in range(6, 9):
        g.observe(make_window(i, "G", "v1"))
    assert g.state == State.RESOLVED


def events(decisions, kind):
    return [(d.window.index, e) for d in decisions for e in d.events if e.kind == kind]


@pytest.mark.parametrize(
    ("codes", "reported_at"),
    [
        ("GGNNG", []),  # two quiet windows are not worth a mention
        ("GGNNNG", [4]),  # said once, when the limit is reached
        ("GGNNNNNN", [4]),  # and not repeated while it stays quiet
        ("NNNGNNN", [2, 6]),  # a judged window starts the count again
        ("BNNN", [3]),  # also said while a suspect is being watched
    ],
)
def test_the_guardian_says_when_there_is_too_little_traffic_to_judge(codes, reported_at, baseline, cfg):
    _, decisions = run_codes(codes, baseline, cfg)
    assert [i for i, _ in events(decisions, "no_signal")] == reported_at
    assert all(d.action == "none" for d in decisions)  # quiet traffic is not a fault


def test_nothing_is_acted_on_after_unresolved(baseline, cfg):
    g, _ = run_codes("BBB" + "B" * 10, baseline, cfg)
    assert g.state == State.UNRESOLVED
    d = g.observe(make_window(99, "G"))
    assert g.state == State.UNRESOLVED and d.action == "none" and d.rejected


def test_a_new_incident_can_start_after_resolution(baseline, cfg):
    g, _ = run_codes("BBBGGG", baseline, cfg)
    assert g.state == State.RESOLVED
    g.observe(make_window(20, "B"))
    assert g.state == State.SUSPECT


def test_breaches_from_a_closed_incident_do_not_count_towards_the_next_one(baseline, cfg):
    g, decisions = run_codes("BBB" + "BBBB" + "GGG" + "B", baseline, cfg)
    assert g.state == State.SUSPECT and decisions[-1].action == "none"  # one bad window is only a suspect


@pytest.mark.parametrize("codes", ["BBB", "BBGBBGB"])
def test_a_failing_v1_is_handed_to_a_person_not_rolled_back_to_itself(codes, baseline, cfg):
    g, decisions = run_codes(codes, baseline, cfg, version="v1")
    assert g.state == State.UNRESOLVED
    assert all(d.action == "none" for d in decisions)
    assert not events(decisions, "rollback_decided") and not events(decisions, "rolled_back")
    [(_, event)] = events(decisions, "unresolved")
    assert "needs a person" in event.label


def test_v1_failing_after_a_resolved_incident_is_handed_to_a_person(baseline, cfg):
    g, decisions = run_codes("BBB" + "GGG" + "BBB", baseline, cfg)
    assert g.state == State.UNRESOLVED and sum(d.action == "rollback" for d in decisions) == 1


def test_the_reason_says_which_rule_was_met(baseline, cfg):
    in_a_row = events(run_codes("BBB", baseline, cfg)[1], "rollback_decided")[0][1]
    on_and_off = events(run_codes("BBGBBGB", baseline, cfg)[1], "rollback_decided")[0][1]
    assert "3 breaching windows in a row" in in_a_row.reason
    assert "5 of the last 7 judged windows breached" in on_and_off.reason


def test_custom_limits_are_respected(baseline):
    cfg = PolicyConfig(breach_windows=5)
    _, decisions = run_codes("BBBB", baseline, cfg)
    assert all(d.action == "none" for d in decisions)

from __future__ import annotations

from dataclasses import replace

import pytest

from app.domain.policy import PolicyConfig
from app.runner import evaluate_scenario, run_virtual
from app.sim.faults import Effect, FaultProfile
from app.sim.scenarios import SCENARIOS
from app.sim.virtual import VirtualWorld


def test_same_seed_gives_identical_windows():
    sc = SCENARIOS["hard_fault"]
    a = VirtualWorld(sc, 3, PolicyConfig())
    b = VirtualWorld(sc, 3, PolicyConfig())
    assert [a.window(i, "v2") for i in range(20)] == [b.window(i, "v2") for i in range(20)]


def test_same_seed_gives_the_same_incident():
    a, b = (
        run_virtual(SCENARIOS["hard_fault"], 11, use_anomaly=False),
        run_virtual(SCENARIOS["hard_fault"], 11, use_anomaly=False),
    )
    assert [(e.window_index, e.kind) for e in a.events] == [(e.window_index, e.kind) for e in b.events]
    assert a.summary == b.summary


def test_different_seeds_differ():
    a = VirtualWorld(SCENARIOS["healthy"], 1, PolicyConfig()).window(2, "v1")
    b = VirtualWorld(SCENARIOS["healthy"], 2, PolicyConfig()).window(2, "v1")
    assert a != b


def test_baseline_windows_are_not_judged():
    r = run_virtual(SCENARIOS["healthy"], 1, use_anomaly=False)
    cfg = PolicyConfig()
    assert all("not judged" in d.reasons[0] for d in r.decisions[: cfg.baseline_windows])


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_every_scenario_ends_as_expected_across_seeds(name):
    row = evaluate_scenario(SCENARIOS[name], range(30), use_anomaly=False)
    assert row["matches_expected"] == 30, row["outcomes"]


def test_healthy_releases_never_roll_back():
    assert evaluate_scenario(SCENARIOS["healthy"], range(100), use_anomaly=False)["rollbacks"] == 0


def test_a_transient_spike_is_dismissed_without_a_rollback():
    row = evaluate_scenario(SCENARIOS["transient_spike"], range(50), use_anomaly=False)
    assert row["rollbacks"] == 0 and row["outcomes"] == {"dismissed": 50}


def test_a_two_window_blip_is_what_separates_the_default_from_a_quicker_setting():
    blip = SCENARIOS["longer_blip"]
    assert evaluate_scenario(blip, range(50), use_anomaly=False)["outcomes"] == {"dismissed": 50}
    quicker = replace(PolicyConfig(), breach_windows=2)
    assert evaluate_scenario(blip, range(50), quicker, use_anomaly=False)["false_rollbacks"] == 50


def test_unusual_but_harmless_traffic_causes_no_rollback():
    assert evaluate_scenario(SCENARIOS["traffic_shift"], range(50), use_anomaly=False)["false_rollbacks"] == 0


def test_hard_fault_is_detected_after_exactly_the_sustained_limit():
    cfg = PolicyConfig()
    for seed in range(20):
        s = run_virtual(SCENARIOS["hard_fault"], seed, use_anomaly=False).summary
        assert s.detection_delay_s == cfg.breach_windows * cfg.window_seconds
        assert s.time_to_recovery_s == cfg.verify_windows * cfg.window_seconds


def test_a_hung_release_is_seen_as_errors_not_as_silence():
    cfg = PolicyConfig()
    w = VirtualWorld(SCENARIOS["hung_release"], 1, cfg).window(10, "v2")
    assert w.errors == w.requests > cfg.min_requests and w.p95_ms == cfg.request_timeout_ms
    for seed in range(20):
        s = run_virtual(SCENARIOS["hung_release"], seed, use_anomaly=False).summary
        assert s.outcome == "resolved" and s.detection_delay_s == cfg.breach_windows * cfg.window_seconds


def test_a_flapping_fault_is_rolled_back_even_though_it_never_breaches_three_times_in_a_row():
    for seed in range(20):
        r = run_virtual(SCENARIOS["flapping_fault"], seed, use_anomaly=False)
        before = [d.verdict.status for d in r.decisions if d.window.version == "v2"]
        assert "breach breach breach" not in " ".join(before)
        assert r.summary.rolled_back and r.summary.outcome == "resolved"


def test_a_slow_burn_takes_longer_to_detect_than_a_hard_fault():
    hard = evaluate_scenario(SCENARIOS["hard_fault"], range(20), use_anomaly=False)["detection_delay_s"][
        "mean"
    ]
    slow = evaluate_scenario(SCENARIOS["slow_burn"], range(20), use_anomaly=False)["detection_delay_s"][
        "mean"
    ]
    assert slow > hard


def test_a_fault_in_both_versions_is_never_reported_as_recovered():
    for seed in range(20):
        r = run_virtual(SCENARIOS["fault_in_both_versions"], seed, use_anomaly=False)
        assert r.summary.rolled_back and r.summary.outcome == "unresolved"
        assert r.summary.time_to_recovery_s is None
        assert not any(e.kind == "resolved" for e in r.events)
        assert str(r.decisions[-1].state_after) == "unresolved"


class V1FailsLater(FaultProfile):
    """v2 fails at window 8 and v1 at window 20, so the first incident resolves and the second cannot."""

    def effect(self, version: str, window_index: int) -> Effect:
        bad = window_index >= (8 if version == "v2" else 20)
        return Effect(800.0, 0.2) if bad else Effect()


def test_a_run_reports_its_worst_incident_not_its_first():
    scenario = replace(SCENARIOS["hard_fault"], fault=V1FailsLater("both_versions", start_window=8))
    r = run_virtual(scenario, 42, use_anomaly=False)
    assert [(i.outcome, i.rolled_back) for i in r.incidents] == [("resolved", True), ("unresolved", False)]
    assert r.summary.outcome == "unresolved"


def test_a_run_that_ends_mid_recovery_is_open_not_resolved():
    scenario = replace(SCENARIOS["hard_fault"], total_windows=12)
    s = run_virtual(scenario, 1, use_anomaly=False).summary
    assert s.rolled_back and s.outcome == "open" and s.time_to_recovery_s is None


def test_the_timeline_of_a_resolved_incident_is_complete_and_ordered():
    r = run_virtual(SCENARIOS["hard_fault"], 42, use_anomaly=False)
    assert [e.kind for e in r.events] == [
        "deployed",
        "fault_started",
        "suspect",
        "rollback_decided",
        "rolled_back",
        "resolved",
    ]
    assert all(e.reason for e in r.events)
    assert [i.outcome for i in r.incidents] == ["resolved"] and r.incidents[0].rolled_back


def test_rollback_switches_the_serving_version_back_to_v1():
    r = run_virtual(SCENARIOS["hard_fault"], 42, use_anomaly=False)
    rolled = next(d for d in r.decisions if d.action == "rollback")
    after = [d.window.version for d in r.decisions if d.window.index > rolled.window.index]
    assert after and set(after) == {"v1"}


def test_the_evaluation_reports_the_first_bad_window_beside_the_first_anomaly_alert():
    cfg = PolicyConfig()
    row = evaluate_scenario(SCENARIOS["hard_fault"], range(5), use_anomaly=False)
    assert row["first_breach_delay_s"] == {"n": 5, "mean": cfg.window_seconds, "sd": 0.0}
    assert (
        evaluate_scenario(SCENARIOS["healthy"], range(5), use_anomaly=False)["first_breach_delay_s"]["n"] == 0
    )


def test_a_harmless_change_in_traffic_is_not_recorded_as_a_fault():
    kinds = {
        name: [e.kind for e in run_virtual(SCENARIOS[name], 1, use_anomaly=False).events]
        for name in SCENARIOS
    }
    assert "unusual_traffic" in kinds["traffic_shift"] and "fault_started" not in kinds["traffic_shift"]
    assert "fault_started" in kinds["hard_fault"] and "unusual_traffic" not in kinds["hard_fault"]


def test_the_anomaly_score_is_attached_when_enabled_and_outcomes_still_match():
    row = evaluate_scenario(SCENARIOS["hard_fault"], range(5))
    assert row["matches_expected"] == 5 and row["anomaly_first_alert_delay_s"]["n"] == 5

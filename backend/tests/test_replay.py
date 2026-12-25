"""Recordings: what may be in one, and what a replay may and may not claim."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.domain.policy import PolicyConfig
from app.recorded import service
from app.recorded.record import PLANS, RELEASE
from app.recorded.replay import (
    RECORDINGS,
    BadRecording,
    describe,
    load,
    replay,
    save,
    verdicts,
)
from app.runner import run_virtual
from app.sim.scenarios import SCENARIOS

GOOD = {
    "title": "Toy",
    "about": "Made by hand: for a test.",
    "made": "25 December 2026",
    "window_seconds": "5",
    "fault_start": "unknown",
    "should_end": "unknown",
}


def write(tmp_path, versions: str, bad: set[int], rows: dict[int, str] | None = None, **meta: str):
    """One window per letter of `versions` (1 is v1, 2 is v2). Windows in `bad` have failing requests."""
    lines = [f"# {k}: {v}" for k, v in (GOOD | meta).items() if v]
    lines.append("index,version,requests,errors,p50_ms,p95_ms")
    for i, v in enumerate(versions):
        lines.append((rows or {}).get(i, f"{i},v{v},100,{40 if i in bad else 0},50,90"))
    path = tmp_path / "toy.csv"
    path.write_text("\n".join(lines) + "\n")
    return path


def test_a_recording_that_went_back_to_v1_is_followed_to_verified_recovery(tmp_path):
    r = replay(load(write(tmp_path, "111112221111", {5, 6, 7})))
    assert (r.outcome, r.stopped_at, r.rollback.window.index) == ("resolved", None, 7)
    assert r.run.summary.time_to_recovery_s == 15


def test_a_recording_that_stayed_on_v2_stops_at_the_rollback_it_cannot_show(tmp_path):
    r = replay(load(write(tmp_path, "111112222222", {5, 6, 7, 8, 9})))
    assert (r.outcome, r.stopped_at, len(r.run.decisions)) == ("would_roll_back", 7, 8)
    assert r.run.summary.time_to_recovery_s is None
    assert "what would have happened next is not known" in " ".join(describe(r))


@pytest.mark.parametrize(
    ("window_seconds", "still_v2", "shows_the_switch"),
    [("5", 1, True), ("5", 2, False), ("1", 2, True), ("1", 3, False), ("0.5", 4, True), ("0.5", 5, False)],
)
def test_old_requests_may_finish_for_as_long_as_a_request_can_take(
    tmp_path, window_seconds, still_v2, shows_the_switch
):
    """A request gives up after 2 s. That is less than one 5 s window, but two windows of 1 s."""
    versions = "11111222" + "2" * still_v2 + "1" * 6
    r = replay(load(write(tmp_path, versions, {5, 6, 7}, window_seconds=window_seconds)))
    assert r.rollback.window.index == 7
    assert (r.stopped_at is None) == shows_the_switch
    assert r.outcome == ("resolved" if shows_the_switch else "would_roll_back")


@pytest.mark.parametrize("versions", ["111112221111", "111112222222"])
def test_an_unknown_fault_time_is_said_and_never_guessed(tmp_path, versions):
    r = replay(load(write(tmp_path, versions, {5, 6, 7})))
    assert r.run.summary.detection_delay_s is None and r.run.summary.fault_start_s is None
    assert "When the fault began is not known" in " ".join(describe(r))


def test_a_known_fault_time_gives_a_delay(tmp_path):
    r = replay(load(write(tmp_path, "111112221111", {5, 6, 7}, fault_start="25")))
    assert r.run.summary.detection_delay_s == 15


def test_whether_it_ended_right_is_only_judged_when_the_recording_says_how_it_should(tmp_path):
    def judged(versions: str, bad: set[int], should_end: str) -> bool | None:
        return replay(load(write(tmp_path, versions, bad, should_end=should_end))).as_expected

    assert judged("111112221111", {5, 6, 7}, "unknown") is None
    assert judged("111112221111", {5, 6, 7}, "resolved") is True
    assert judged("111112222222", {5, 6, 7}, "resolved") is True  # asking for the rollback was right
    assert judged("111112222222", {5, 6, 7}, "dismissed") is False  # v2 would have got over it
    assert judged("111112222222", {5, 6}, "dismissed") is True
    assert judged("111112222222", set(), "none") is True


def test_replaying_a_simulated_run_repeats_its_decisions(tmp_path):
    """The same guardian, whatever the windows came from."""
    for name in ("healthy", "hard_fault", "flapping_fault", "transient_spike", "fault_in_both_versions"):
        run = run_virtual(SCENARIOS[name], 3, use_anomaly=False)
        toy = load(write(tmp_path, "11111", set()))
        path = tmp_path / f"{name}.csv"
        save(replace(toy, name=name, windows=tuple(d.window for d in run.decisions)), path)
        again = replay(load(path))
        assert [d.state_after for d in again.run.decisions] == [d.state_after for d in run.decisions], name
        assert again.outcome == run.summary.outcome


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"made": ""}, "must include # made"),
        ({"window_seconds": "0"}, "above zero"),
        ({"window_seconds": "five"}, "window_seconds is not a number"),
        ({"fault_start": "soon"}, "fault_start is not a number"),
        ({"should_end": "fine"}, "should_end must be one of"),
        ({"rows": {4: "4,v3,100,0,50,90"}}, "line 12: version must be v1 or v2"),
        ({"rows": {4: "4,v1,10,20,50,90"}}, "more errors"),
        ({"rows": {4: "4,v1,nan,0,50,90"}}, "requests must be zero or more"),
        ({"rows": {4: "4,v1,1.5,0,50,90"}}, "whole number"),
        ({"rows": {4: "4,v1,-1,0,50,90"}}, "zero or more"),
        ({"rows": {4: "4,v1,100"}}, "errors is not a number"),
        ({"rows": {4: "9,v1,100,0,50,90"}}, "expected window 4"),
        ({"rows": {0: "0,v2,100,0,50,90"}}, "must be from v1"),
        ({"versions": "1111"}, "needs more than 4 windows"),
    ],
)
def test_a_broken_recording_is_refused_with_the_reason(tmp_path, changes, message):
    changes = dict(changes)
    versions, rows = changes.pop("versions", "11111122"), changes.pop("rows", None)
    with pytest.raises(BadRecording, match=message):
        replay(load(write(tmp_path, versions, set(), rows, **changes)))


def test_a_missing_column_is_named(tmp_path):
    path = write(tmp_path, "111111", set())
    path.write_text(path.read_text().replace(",p95_ms", ""))
    with pytest.raises(BadRecording, match="p95_ms column is missing"):
        load(path)


def test_saving_and_loading_gives_the_same_recording(tmp_path):
    first = load(write(tmp_path, "111112221111", {5, 6, 7}))
    save(first, tmp_path / "toy.csv")
    assert load(tmp_path / "toy.csv") == first


def test_both_order_checks_give_the_same_answer():
    """The slow one is a mistake that tests of its answers do not catch. That is the point of it."""
    for lines in ([1, 2, 3], [1, 2, 1], [], [5, 5]):
        assert service.has_repeat_slow(lines) == service.has_repeat_quick(lines)


@pytest.mark.parametrize("name", list(PLANS))
def test_the_recordings_in_the_repo_follow_their_plans(name):
    recording, plan = load(RECORDINGS / f"{name}.csv"), PLANS[name]
    assert (recording.title, recording.about, recording.should_end) == (
        plan.title,
        plan.about,
        plan.should_end,
    )
    assert len(recording.windows) == len(plan.rates)
    assert recording.released_window == RELEASE
    assert recording.window_seconds == PolicyConfig().window_seconds
    went_back = any(w.version == "v1" for w in recording.windows[RELEASE + 1 :])
    assert went_back == (plan.guarded and plan.should_end == "resolved")
    if plan.guarded:  # the replay must not stop short of what really happened
        assert replay(recording).stopped_at is None


def test_verdicts_cover_the_windows_after_a_replay_stops(tmp_path):
    recording = load(write(tmp_path, "111112222222", {5, 6, 7, 8}))
    assert verdicts(recording).count("breach") == 4

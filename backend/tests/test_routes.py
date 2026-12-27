"""Each route judged by itself: a fault on one address is found, and a short blip still never causes a rollback."""

from __future__ import annotations

import random
from dataclasses import replace

import pytest

from app.domain.guardian import Guardian
from app.domain.policy import Baseline, PolicyConfig, Window, compute_baseline, judge_window, p95
from app.domain.routes import Routes, Sample, route_baselines
from app.domain.state_machine import State

CFG = replace(PolicyConfig(), latency_floor_ms=150, error_margin=0.05)
ROUTES = {"GET /": 5, "GET /books": 5, "GET /books/{id}": 10, "POST /checkout": 5}
FINE, FAILED, SLOW = Sample(True, 25), Sample(False, 25), Sample(True, 700)


def window(**bad) -> dict[str, list[Sample]]:
    """One window. `book=[FAILED]` puts these samples in place of as many good ones."""
    names = {"home": "GET /", "books": "GET /books", "book": "GET /books/{id}", "checkout": "POST /checkout"}
    made = {route: [FINE] * count for route, count in ROUTES.items()}
    for name, samples in bad.items():
        made[names[name]][: len(samples)] = samples
    return made


def average(index: int, samples: dict[str, list[Sample]], version: str = "v2") -> Window:
    flat = [s for route in samples.values() for s in route]
    ms = [s.ms for s in flat]
    return Window(
        index, version, index * 5.0, index * 5.0 + 5, len(flat), sum(not s.ok for s in flat), 25, p95(ms)
    )


def watch(windows, cfg=CFG, learned=None):
    """What the guardian makes of these windows of a new version."""
    learned = learned or [window()] * 4
    guardian = Guardian(cfg, compute_baseline([average(i, w, "v1") for i, w in enumerate(learned)]))
    routes, decisions = Routes(cfg, route_baselines(learned), "v2"), []
    for i, w in enumerate(windows):
        trouble = routes.look(i, w)
        decisions.append(guardian.observe(average(i, w), [t.reason for t in trouble]))
        if decisions[-1].action == "rollback":
            break
    return guardian, decisions


def words(decisions) -> str:
    return "".join({"healthy": "G", "breach": "B", "no_data": "N"}[d.verdict.status] for d in decisions)


def test_one_broken_item_is_found_although_the_average_looks_fine():
    broken = window(book=[FAILED])
    alone = judge_window(average(0, broken), Baseline(25, 0), CFG)
    assert alone.status == "healthy"  # 1 of 25 is 4%, which is all that the average shows
    guardian, decisions = watch([broken] * 6)
    assert words(decisions) == "GGBBB" and decisions[-1].action == "rollback"
    assert "GET /books/{id}, over its last 40 requests: Error rate 10.0% is above the 5% limit" in " ".join(
        decisions[-1].verdict.reasons
    )


def test_one_slow_item_is_found_although_the_average_looks_fine():
    slow = window(book=[SLOW])
    assert judge_window(average(0, slow), Baseline(25, 0), CFG).status == "healthy"
    _, decisions = watch([slow] * 6)
    assert decisions[-1].action == "rollback" and "p95 latency" in decisions[-1].verdict.reasons[0]


@pytest.mark.parametrize(
    "blip",
    [window(home=[FAILED] * 5), window(checkout=[SLOW] * 5), window(book=[FAILED] * 2, books=[SLOW] * 2)],
)
def test_one_blip_makes_one_bad_window_and_not_one_for_each_that_remembers_it(blip):
    good = window()
    guardian, decisions = watch([good, good, good, blip, good, good, good, good, good])
    assert words(decisions) == "GGGBGGGGG" and guardian.state == State.HEALTHY
    assert all(d.action == "none" for d in decisions)


def test_a_route_is_not_judged_before_there_are_enough_requests():
    _, decisions = watch([window(home=[FAILED])] * 3)
    assert words(decisions) == "GGG"  # 3 of 15 failed, but 15 are too few to say


def test_one_or_two_odd_requests_say_nothing():
    good = window()
    for odd in (Sample(False, 25), Sample(True, 1999), Sample(False, 2000)):
        once = window(home=[odd])
        assert words(watch([good, good, good, once, once, good, good])[1]) == "GGGGGGG"


def test_a_route_is_compared_with_what_was_normal_for_it():
    slow_but_normal = window(checkout=[Sample(True, 300)] * 5)
    assert words(watch([slow_but_normal] * 5, learned=[slow_but_normal] * 4)[1]) == "GGGGG"
    _, decisions = watch([slow_but_normal] * 6)  # the same speed where 25 ms was normal
    assert decisions[-1].action == "rollback"


def test_recovery_is_checked_on_every_route_too():
    broken = window(book=[FAILED])  # in both versions, and too little to show in the average
    guardian, decisions = watch([broken] * 6)
    guardian.confirm_rollback(decisions[-1], "v1")
    old = Routes(CFG, route_baselines([window()] * 4), "v1")
    for i in range(5):
        old.look(i, broken)  # the old version is measured beside the new one all the time
    for i in range(5, 20):
        guardian.observe(average(i, broken, "v1"), [t.reason for t in old.look(i, broken)])
    assert guardian.state == State.UNRESOLVED


def test_a_healthy_app_with_noise_is_left_alone():
    """On Render half of the requests took up to 26 ms and 95 of 100 up to 33, and none of 6,200 failed (26 December
    2026). This is a little worse: one in 200 takes up to 400 ms longer, and one in 5,000 fails."""
    rng = random.Random(7)

    def one() -> Sample:
        ms = rng.lognormvariate(3.3, 0.2) + (rng.uniform(50, 400) if rng.random() < 0.005 else 0)
        return Sample(rng.random() > 0.0002, ms)

    def noisy() -> dict[str, list[Sample]]:
        return {route: [one() for _ in range(count)] for route, count in ROUTES.items()}

    decisions = [
        d
        for _ in range(300)
        for d in watch([noisy() for _ in range(24)], learned=[noisy() for _ in range(4)])[1]
    ]
    assert not any(d.action == "rollback" for d in decisions)
    assert sum(d.verdict.status == "breach" for d in decisions) / len(decisions) < 0.01


# -- limits that an app sets for itself --------------------------------------------------------------------------------
def steady(errors: int, ms: float = 25) -> Window:
    return Window(0, "v2", 0, 5, 100, errors, ms, ms)


@pytest.mark.parametrize("errors, bad", [(6, False), (11, False), (12, True)])
def test_an_app_that_always_had_errors_is_not_blamed_for_the_same_ones(errors, bad):
    always_six = Baseline(25, 0.06)
    assert (judge_window(steady(errors), always_six, CFG).status == "breach") == bad
    assert (
        judge_window(steady(errors), always_six, PolicyConfig()).status == "breach"
    )  # what the fixed limit says


def test_a_margin_never_makes_the_limit_stricter_than_the_fixed_one():
    assert judge_window(steady(5), Baseline(25, 0), replace(CFG, error_margin=0.01)).status == "healthy"


def test_a_fast_app_that_becomes_slow_is_noticed():
    fast = Baseline(20, 0)
    assert judge_window(steady(0, 300), fast, CFG).status == "breach"
    assert judge_window(steady(0, 140), fast, CFG).status == "healthy"  # seven times slower, but still quick
    assert judge_window(steady(0, 300), fast, PolicyConfig()).status == "healthy"  # hidden by the fixed floor

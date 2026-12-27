"""The rules that must never break: sandbox only, thresholds decide, ML is advisory."""

from __future__ import annotations

import asyncio
import subprocess
import sys

import httpx
import pytest

from app.domain.policy import PolicyConfig
from app.domain.router import Router, SafetyViolation
from app.live.collector import Collector
from app.live.router_app import create_router_app
from app.runner import run_virtual
from app.sim.scenarios import SCENARIOS


@pytest.mark.parametrize("target", ["prod", "v3", "", "production-db", "v1 ", "V1"])
def test_router_refuses_anything_outside_the_sandbox(target):
    router = Router("v1")
    with pytest.raises(SafetyViolation):
        router.switch(target)
    assert router.active == "v1"


def test_router_switches_between_sandbox_versions():
    router = Router("v1")
    router.switch("v2")
    router.switch("v1")
    assert router.history == ["v1", "v2", "v1"]


def test_live_router_admin_endpoint_refuses_non_sandbox_targets():
    async def go():
        clients = {v: httpx.AsyncClient(base_url="http://x") for v in ("v1", "v2")}
        app, _ = create_router_app(clients, Collector(), request_timeout_ms=PolicyConfig().request_timeout_ms)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://r") as c:
            bad = await c.put("/admin/route", json={"version": "prod"})
            ok = await c.put("/admin/route", json={"version": "v2"})
            return bad.status_code, ok.status_code

    assert asyncio.run(go()) == (403, 200)


class BrokenScorer:
    def score(self, window, prev):
        raise RuntimeError("model exploded")


class AlwaysAlarmed:
    def score(self, window, prev):
        return 0.99


def trace(result):
    return [(d.window.index, d.action, str(d.state_after)) for d in result.decisions]


def test_thresholds_still_decide_when_the_anomaly_scorer_throws():
    scenario = SCENARIOS["hard_fault"]
    without = run_virtual(scenario, 5, use_anomaly=False)
    broken = run_virtual(scenario, 5, scorer=BrokenScorer())
    assert trace(without) == trace(broken)
    assert broken.summary.outcome == "resolved"


def test_a_maximal_anomaly_score_alone_never_triggers_anything():
    result = run_virtual(SCENARIOS["healthy"], 5, scorer=AlwaysAlarmed())
    assert all(d.anomaly_score == 0.99 for d in result.decisions[4:])
    assert not result.summary.rolled_back and result.summary.outcome == "none"
    assert all(d.disagreement == "anomaly_high_thresholds_ok" for d in result.decisions[4:])


def test_the_anomaly_score_never_changes_a_decision():
    for name in SCENARIOS:
        on = run_virtual(SCENARIOS[name], 9, use_anomaly=True)
        off = run_virtual(SCENARIOS[name], 9, use_anomaly=False)
        assert trace(on) == trace(off), name


def test_no_text_claims_a_root_cause():
    for scenario in SCENARIOS.values():
        r = run_virtual(scenario, 1)
        texts = [e.label + " " + e.reason for e in r.events] + [x for d in r.decisions for x in d.reasons]
        assert not any("root cause" in t.lower() for t in texts)


def test_the_guardian_starts_without_the_anomaly_library():
    """Rule 2: it must work with no scorer present. On a small server the library is not even installed."""
    code = "import sys, app.domain.guardian, app.domain.router; print('sklearn' in sys.modules, 'numpy' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.split() == ["False", "False"]


def test_the_server_does_not_load_the_anomaly_library_before_it_is_needed():
    code = "import sys, app.main; print('sklearn' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.split() == ["False"]

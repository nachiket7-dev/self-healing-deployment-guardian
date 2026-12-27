"""Live mode: real HTTP between traffic, router and demo services (in-process, no ports)."""

from __future__ import annotations

import asyncio
import dataclasses

import httpx

from app.domain.policy import Window
from app.live.collector import Collector, Sample
from app.live.harness import NormalSpeedScorer, run_live
from app.live.router_app import create_router_app
from app.live.service import create_demo_service
from app.sim.scenarios import SCENARIOS


def statuses(seed: int, version: str = "v2") -> list[int]:
    async def go():
        app = create_demo_service(version, seed, time_scale=0.0)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://s") as c:
            await c.put("/admin/faults", json={"extra_latency_ms": 0, "error_rate": 0.3})
            return [(await c.get("/work", params={"rid": i})).status_code for i in range(200)]

    return asyncio.run(go())


def test_demo_service_behaviour_is_seeded():
    assert statuses(1) == statuses(1)
    assert statuses(1) != statuses(2)
    assert 0.2 < statuses(1).count(500) / 200 < 0.4  # the error fault is applied at roughly the set rate


def test_end_to_end_incident_over_real_http_rolls_back_and_recovers():
    scenario = dataclasses.replace(SCENARIOS["hard_fault"], total_windows=16)
    result = asyncio.run(run_live(scenario, 42, time_scale=0.1, rps=100))
    assert result.mode == "live"
    assert result.summary.rolled_back and result.summary.outcome == "resolved"
    after = [d.window.version for d in result.decisions if d.state_before.value == "verifying"]
    assert "v1" in after


def test_the_router_answers_504_when_a_version_stops_answering():
    async def go():
        app = create_demo_service("v1", 1, time_scale=1.0)
        upstream = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://s")
        await upstream.put("/admin/faults", json={"extra_latency_ms": 60_000, "error_rate": 0})
        collector = Collector()
        router, _ = create_router_app({"v1": upstream}, collector, request_timeout_ms=50)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=router), base_url="http://r") as c:
            res = await c.get("/work")
        await upstream.aclose()
        return res.status_code, [s.status for s in collector.samples]

    assert asyncio.run(go()) == (504, [504])


def test_a_window_holds_only_the_requests_of_the_version_it_is_about():
    """After a switch, requests are still under way to the other version. Its failures must not count for this one."""
    late = [Sample(5.0 + k / 10, "v2", 504, 2000) for k in range(8)]
    ours = [Sample(5.0 + k / 10, "v1", 200, 90) for k in range(5)]
    window = Collector([*late, *ours]).close_window(1, 0.0, 5.0, "v1")
    assert (window.version, window.requests, window.errors, window.p95_ms) == ("v1", 5, 0, 90)


def test_an_answer_of_404_is_a_failure():
    answers = [Sample(k / 10, "v2", status, 90) for k, status in enumerate((200, 404, 500, 302))]
    assert Collector(answers).close_window(0, 0.0, 5.0, "v2").errors == 2


def test_a_request_that_fails_in_an_unexpected_way_is_still_counted():
    """An overloaded service can drop a connection so abruptly that the HTTP library itself trips over it.
    The router used to let that through without recording it, so the guardian never saw the failure."""

    class Trips(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            raise AttributeError("'NoneType' object has no attribute 'getpeername'")

    async def go():
        upstream = httpx.AsyncClient(transport=Trips(), base_url="http://s")
        collector = Collector()
        router, _ = create_router_app({"v1": upstream}, collector, request_timeout_ms=50)
        transport = httpx.ASGITransport(app=router, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://r") as c:
            res = await c.get("/work")
        await upstream.aclose()
        return res.status_code, [s.status for s in collector.samples]

    assert asyncio.run(go()) == (502, [502])


def test_a_hung_release_is_rolled_back_over_real_http():
    scenario = dataclasses.replace(SCENARIOS["hung_release"], total_windows=16)
    result = asyncio.run(run_live(scenario, 42, time_scale=0.1, rps=100))
    assert result.summary.rolled_back and result.summary.outcome == "resolved"


def test_a_sped_up_window_is_scored_at_normal_speed():
    seen = []

    class Spy:
        def score(self, window, prev):
            seen.append((window.p50_ms, window.p95_ms, window.requests, prev))
            return 0.5

    window = Window(5, "v2", 5.0, 6.0, 100, 1, p50_ms=18.0, p95_ms=32.0)
    assert NormalSpeedScorer(Spy(), 0.2).score(window, None) == 0.5
    assert seen == [(90.0, 160.0, 100, None)]

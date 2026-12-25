"""Live mode: real HTTP between the traffic generator, router and demo services.

Everything runs in one process over ASGI transports, so there are no ports to manage and tests stay
reliable. The controller talks to the router only through its HTTP admin endpoint, exactly as it
would with separate processes. Latencies and the window length are scaled by `time_scale` so a demo
does not take minutes.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import replace

import httpx

from ..domain.anomaly import AnomalyScorer
from ..domain.guardian import Decision, Guardian
from ..domain.policy import PolicyConfig, Window, compute_baseline
from ..domain.router import RELEASE_VERSION, STABLE_VERSION
from ..runner import RunResult, baseline_decision, default_scorer, finalize, run_events
from ..sim.scenarios import Scenario
from ..sim.virtual import WorldConfig
from .collector import Collector
from .router_app import create_router_app
from .service import Faults, create_demo_service
from .traffic import generate_traffic

BASE = "http://sandbox"


def _client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE, timeout=30.0)


class NormalSpeedScorer:
    """Scores sped-up windows with a model trained at normal speed, by undoing the speed-up first."""

    def __init__(self, scorer: AnomalyScorer, time_scale: float):
        self.scorer = scorer
        self.time_scale = time_scale

    def _normal(self, w: Window | None) -> Window | None:
        return w and replace(w, p50_ms=w.p50_ms / self.time_scale, p95_ms=w.p95_ms / self.time_scale)

    def score(self, window: Window, prev: Window | None) -> float | None:
        return self.scorer.score(self._normal(window), self._normal(prev))


async def watch(
    cfg: PolicyConfig,
    total_windows: int,
    release_window: int,
    *,
    t0: float,
    prepare: Callable[[int], Awaitable[None]],
    read: Callable[[int], Awaitable[Window]],
    switch: Callable[[str], Awaitable[None]],
    scorer: AnomalyScorer | NormalSpeedScorer | None = None,
    act: bool = True,
) -> AsyncIterator[tuple[Guardian | None, Decision]]:
    """The loop every real-time run shares: release v2, judge each window as it closes, and switch back.

    `t0` is when window 0 began. With `act=False` the guardian is ignored, to see what happens without it.
    """
    learned: list[Window] = []
    guardian: Guardian | None = None
    for idx in range(total_windows):
        if idx == release_window:
            await switch(RELEASE_VERSION)
        await prepare(idx)
        await asyncio.sleep(max(0.0, t0 + (idx + 1) * cfg.window_seconds - time.perf_counter()))
        w = await read(idx)
        if guardian is None:
            d = baseline_decision(w)
            learned.append(w)
            if len(learned) == cfg.baseline_windows:
                guardian = Guardian(cfg, compute_baseline(learned), scorer)
        else:
            d = guardian.observe(w)
            if d.action == "rollback" and act:
                await switch(STABLE_VERSION)
                guardian.confirm_rollback(d, STABLE_VERSION)
        yield guardian, d


async def run_live(
    scenario: Scenario,
    seed: int,
    cfg: PolicyConfig | None = None,
    *,
    time_scale: float = 0.2,
    rps: float = 100.0,
    use_anomaly: bool = True,
    on_window: Callable[[RunResult], None] | None = None,
) -> RunResult:
    """Run a scenario in real time. `on_window` is given the run so far each time a window closes."""
    normal = cfg or PolicyConfig()
    cfg = normal.scaled(time_scale)
    scorer = None
    if use_anomaly:  # trained before the clock starts, because it takes a moment
        world = WorldConfig(requests_per_window=round(rps * cfg.window_seconds))
        scorer = NormalSpeedScorer(default_scorer(normal, world), time_scale)
    services = {v: create_demo_service(v, seed, time_scale=time_scale) for v in ("v1", "v2")}
    clients = {v: _client(app) for v, app in services.items()}
    collector = Collector()
    router_app, _ = create_router_app(clients, collector, request_timeout_ms=cfg.request_timeout_ms)
    traffic_client, admin = _client(router_app), _client(router_app)

    rate = {"rps": rps}
    stop = asyncio.Event()
    traffic = asyncio.create_task(generate_traffic(traffic_client, rate, stop))
    applied: dict[str, tuple[float, float]] = {}

    async def apply_faults(idx: int) -> None:
        for v in services:
            eff = scenario.fault.effect(v, idx)
            want = (eff.extra_latency_ms, eff.extra_error_rate)
            if applied.get(v) != want:
                await clients[v].put(
                    "/admin/faults", json=Faults(extra_latency_ms=want[0], error_rate=want[1]).model_dump()
                )
                applied[v] = want
        rate["rps"] = rps * scenario.fault.effect("v1", idx).request_multiplier

    decisions: list[Decision] = []
    guardian: Guardian | None = None

    def so_far() -> RunResult:
        baseline = guardian.baseline if guardian else None
        return finalize(
            scenario, seed, "live", cfg, baseline, decisions, run_events(scenario, cfg), time_scale
        )

    t0 = time.perf_counter()
    active = STABLE_VERSION

    async def switch(version: str) -> None:
        nonlocal active
        resp = await admin.put("/admin/route", json={"version": version})
        resp.raise_for_status()  # a 403 here would mean something tried to leave the sandbox
        active = version

    async def read(idx: int) -> Window:
        return collector.close_window(idx, t0, cfg.window_seconds, active)

    try:
        async for watcher, decision in watch(
            cfg,
            scenario.total_windows,
            scenario.deploy_window,
            t0=t0,
            prepare=apply_faults,
            read=read,
            switch=switch,
            scorer=scorer,
        ):
            guardian = watcher
            decisions.append(decision)
            if on_window:
                on_window(so_far())
    finally:
        stop.set()
        await traffic
        for c in (traffic_client, admin, *clients.values()):
            await c.aclose()
    return so_far()

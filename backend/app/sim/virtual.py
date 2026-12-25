"""Virtual-time world: the same router, policy and state machine, driven by a simulated clock.

A whole incident runs in milliseconds, so N-seed evaluation is fast and repeatable. Every draw comes
from a generator seeded by (seed, window index), so the same seed gives the same windows.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..domain.policy import PolicyConfig, Window
from .scenarios import Scenario


@dataclass(frozen=True)
class WorldConfig:
    requests_per_window: int = 120
    base_latency_ms: float = 90.0
    latency_sigma: float = 0.35
    base_error_rate: float = 0.004


class VirtualWorld:
    def __init__(self, scenario: Scenario, seed: int, cfg: PolicyConfig, world: WorldConfig | None = None):
        self.scenario = scenario
        self.seed = seed
        self.cfg = cfg
        self.world = world or WorldConfig()

    def window(self, index: int, version: str) -> Window:
        rng = np.random.default_rng(np.random.SeedSequence([self.seed, index]))
        eff = self.scenario.fault.effect(version, index)
        w = self.world
        n = int(rng.poisson(w.requests_per_window * eff.request_multiplier))
        latencies = rng.lognormal(np.log(w.base_latency_ms), w.latency_sigma, n) + eff.extra_latency_ms
        # The live router gives up after the same limit: a request with no answer is an error.
        timed_out = int((latencies > self.cfg.request_timeout_ms).sum())
        latencies = np.minimum(latencies, self.cfg.request_timeout_ms)
        errors = timed_out + int(
            rng.binomial(n - timed_out, min(1.0, w.base_error_rate + eff.extra_error_rate))
        )
        p50, p95 = (float(x) for x in np.percentile(latencies, [50, 95])) if n else (0.0, 0.0)
        start = index * self.cfg.window_seconds
        return Window(index, version, start, start + self.cfg.window_seconds, n, errors, p50, p95)

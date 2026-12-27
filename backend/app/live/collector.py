"""Groups request samples into windows."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..domain.policy import Window


@dataclass(frozen=True)
class Sample:
    t: float  # monotonic seconds when the response arrived
    version: str
    status: int
    latency_ms: float


@dataclass
class Collector:
    samples: list[Sample] = field(default_factory=list)

    def record(self, sample: Sample) -> None:
        self.samples.append(sample)

    def close_window(self, index: int, t0: float, window_seconds: float, version: str) -> Window:
        """The requests that this version answered. Those of the other one, still under way when the router switched,
        say nothing about it. Every request is known to be good, so an answer of 404 is a failure too."""
        lo, hi = t0 + index * window_seconds, t0 + (index + 1) * window_seconds
        inside = [s for s in self.samples if lo <= s.t < hi and s.version == version]
        start = index * window_seconds
        if not inside:
            return Window(index, version, start, start + window_seconds, 0, 0, 0.0, 0.0)
        p50, p95 = (float(x) for x in np.percentile([s.latency_ms for s in inside], [50, 95]))
        errors = sum(s.status >= 400 for s in inside)
        return Window(index, version, start, start + window_seconds, len(inside), errors, p50, p95)

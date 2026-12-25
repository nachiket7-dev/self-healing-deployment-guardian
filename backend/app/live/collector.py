"""Groups request samples into windows."""

from __future__ import annotations

from collections import Counter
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

    def close_window(self, index: int, t0: float, window_seconds: float, fallback_version: str) -> Window:
        lo, hi = t0 + index * window_seconds, t0 + (index + 1) * window_seconds
        inside = [s for s in self.samples if lo <= s.t < hi]
        start = index * window_seconds
        if not inside:
            return Window(index, fallback_version, start, start + window_seconds, 0, 0, 0.0, 0.0)
        version = Counter(s.version for s in inside).most_common(1)[0][0]
        lat = np.array([s.latency_ms for s in inside])
        p50, p95 = (float(x) for x in np.percentile(lat, [50, 95]))
        errors = sum(1 for s in inside if s.status >= 500)
        return Window(index, version, start, start + window_seconds, len(inside), errors, p50, p95)

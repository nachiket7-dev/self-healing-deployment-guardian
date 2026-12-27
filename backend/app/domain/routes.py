"""Judges each route by itself, because a fault on one address can hide in the average of all of them.

One window holds too few requests of a route to say anything, so its last few windows are judged together, by the same
limits. One or two odd requests say nothing. And a route makes a window bad only if it had trouble in that very window
too. Otherwise one short blip would count in every window that still remembers it, and look like a sustained breach."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from statistics import median

from .policy import Baseline, PolicyConfig, Window, error_limit, judge_window, latency_limit, p95


@dataclass(frozen=True)
class Sample:
    """One request: did it work, and how long did it take?"""

    ok: bool
    ms: float


@dataclass(frozen=True)
class Trouble:
    """A route that is beyond its limits, over its last few windows."""

    route: str
    window: Window  # those windows together
    limit: float  # the share of errors that would still have been fine
    normal_ms: float  # what 95 of 100 requests stayed under before
    reasons: tuple[str, ...]

    @property
    def errors(self) -> bool:
        """Errors come first. Otherwise it is slow."""
        return self.window.error_rate > self.limit

    @property
    def reason(self) -> str:
        return f"{self.route}, over its last {self.window.requests} requests: {' '.join(self.reasons)}"


Samples = Mapping[str, Sequence[Sample]]  # the requests of one window, by route


def route_baselines(windows: Sequence[Samples]) -> dict[str, Baseline]:
    """What is normal for each route: all requests of the stable version's first windows together."""
    seen: dict[str, list[Sample]] = {}
    for window in windows:
        for route, samples in window.items():
            seen.setdefault(route, []).extend(samples)
    return {
        route: Baseline(p95([s.ms for s in samples]), sum(not s.ok for s in samples) / len(samples))
        for route, samples in seen.items()
        if samples
    }


class Routes:
    """Watches the routes of one version. Give it every window of that version, in order."""

    def __init__(self, cfg: PolicyConfig, baselines: Mapping[str, Baseline], version: str):
        self.cfg, self.baselines, self.version = cfg, baselines, version
        self._last: dict[str, deque[tuple[Sample, ...]]] = {
            route: deque(maxlen=cfg.route_windows) for route in baselines
        }

    def look(self, index: int, window: Samples) -> tuple[Trouble, ...]:
        """The routes that make this window bad. Usually none."""
        found = []
        for route, normal in self.baselines.items():
            now = tuple(window.get(route, ()))
            self._last[route].append(now)
            samples = [s for w in self._last[route] for s in w]
            together = self._together(index, samples)
            verdict = judge_window(together, normal, self.cfg)
            limit, slowest = error_limit(normal, self.cfg), latency_limit(normal, self.cfg)
            failing = together.error_rate > limit and self._goes_on(samples, now, lambda s: not s.ok)
            slow = together.p95_ms > slowest and self._goes_on(samples, now, lambda s, ms=slowest: s.ms > ms)
            if verdict.status == "breach" and (failing or slow):
                found.append(Trouble(route, together, limit, normal.p95_ms, verdict.reasons))
        return tuple(found)

    def _goes_on(self, samples: list[Sample], now: tuple[Sample, ...], bad: Callable[[Sample], bool]) -> bool:
        """Enough requests had this trouble to mean something, and at least one of them in the newest window."""
        return sum(map(bad, samples)) >= self.cfg.route_requests and any(map(bad, now))

    def _together(self, index: int, samples: list[Sample]) -> Window:
        ms, seconds = [s.ms for s in samples], self.cfg.window_seconds
        end, windows = (index + 1) * seconds, len(next(iter(self._last.values())))
        failed = sum(not s.ok for s in samples)
        return Window(
            index,
            self.version,
            end - windows * seconds,
            end,
            len(samples),
            failed,
            median(ms or [0.0]),
            p95(ms),
        )

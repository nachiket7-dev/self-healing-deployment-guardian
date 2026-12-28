"""The health policy: judge one window of telemetry against fixed thresholds.

This is pure code. It is shared by the virtual-time simulator and the live services, so what is
measured in a fast simulated run is the same logic the live demo uses. The anomaly score is NOT an
input here, by design: thresholds decide, ML is advisory.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from statistics import median, quantiles
from typing import Literal


@dataclass(frozen=True)
class Window:
    """Requests grouped into a short span of time, for the version that served them."""

    index: int
    version: str
    t_start_s: float
    t_end_s: float
    requests: int
    errors: int
    p50_ms: float
    p95_ms: float

    @property
    def error_rate(self) -> float:
        return self.errors / self.requests if self.requests else 0.0


@dataclass(frozen=True)
class PolicyConfig:
    """Every number the policy and state machine use. One place, so tests and docs agree."""

    window_seconds: float = 5.0
    min_requests: int = 20  # fewer requests than this and the window is "no data", never "healthy"
    no_signal_windows: int = 3  # this many "no data" windows in a row are reported, but never acted on
    error_rate_limit: float = 0.05
    error_margin: float = 0.0  # above 0, an app that always had errors may have this much more than normal
    latency_multiple: float = 2.0  # p95 must exceed this many times the baseline...
    latency_floor_ms: float = 400.0  # ...and this absolute floor, so tiny baselines don't flap
    request_timeout_ms: float = 2000.0  # no answer after this long is an error, so a hang is never silence
    breach_windows: int = 3  # N consecutive breaching windows make a sustained breach
    flap_breaches: int = 5  # or this many breaching windows...
    flap_span: int = 10  # ...within this many judged windows, for a fault that comes and goes
    clear_windows: int = 2  # K consecutive good windows bring Suspect back to Healthy (hysteresis)
    verify_windows: int = 3  # M consecutive good windows after rollback verify recovery
    verify_timeout_windows: int = 10  # give up verifying after this many windows
    baseline_windows: int = 4  # first windows of the stable version used as the baseline
    route_windows: int = 4  # a route is judged on this many windows together, as one holds too few requests
    route_requests: int = 3  # and only if this many of them had trouble: one or two odd ones say nothing
    anomaly_high: float = 0.65  # advisory: scores at or above this are shown as "high"

    def scaled(self, time_scale: float) -> PolicyConfig:
        """Shrink latency and window length together for fast live demos and tests."""
        return replace(
            self,
            window_seconds=self.window_seconds * time_scale,
            latency_floor_ms=self.latency_floor_ms * time_scale,
            request_timeout_ms=self.request_timeout_ms * time_scale,
        )


@dataclass(frozen=True)
class ReleaseConfig:
    """What a real release needs besides the policy: how long each step may last."""

    watch_windows: int = 24  # a new version that is still good after this many windows is called good
    decide_windows: int = 36  # and then a person has this long to keep it, while the watch goes on
    most_errors: float = (
        0.2  # if a route fails more often than this on the old version, nothing can be compared
    )
    wake_timeout_s: float = 180.0  # a sleeping service that has not answered by then is given up
    deploy_timeout_s: float = 300.0  # so is a version that is not up by then
    live_answers: int = 3  # answers in a row from the new version before it counts as up
    log_timeout_s: float = 20.0  # Render needs about 3 s to show what a version printed before it stopped
    helper_timeout_s: float = 30.0  # after this the rules' explanation stands on its own
    question_length: int = 300
    request_bytes: int = 4000  # a question of that length fits, whatever letters it is written in
    room_s: float = 1.0  # the page is worked out again after this, once for everybody who watches
    history: int = 20  # past releases on the page; the database keeps the older ones too
    load_tries: int = 3  # to read them after a start; then the guardian goes on without them, and says so

    # What a visitor may do without the key. The free services have limits too: docs/VISION_PLAN.md says how these fit.
    releases_each: int = 5  # by one visitor in a day
    releases_a_day: int = (
        20  # by everybody together. Counted from the past releases, so not more than `history`
    )
    questions_each: int = 20
    questions_a_day: int = 200
    pages_a_minute: int = 60  # of the app, for one visitor


# The rules a person may try other values for on the tuning page, and the range that makes sense for each.
# Everything else in PolicyConfig describes the measurement (window length, timeout) and stays fixed.
TUNABLE: dict[str, tuple[float, float]] = {
    "breach_windows": (1, 10),
    "flap_breaches": (1, PolicyConfig.flap_span),
    "clear_windows": (1, 10),
    "verify_windows": (1, PolicyConfig.verify_timeout_windows),
    "error_rate_limit": (0.01, 0.5),
    "latency_multiple": (1.1, 10),
}


# What an app may set for itself in its app.json. The defaults stay what the published results were made with.
PER_APP = ("error_rate_limit", "error_margin", "latency_multiple", "latency_floor_ms")


@dataclass(frozen=True)
class Baseline:
    p95_ms: float
    error_rate: float


def p95(ms: Sequence[float]) -> float:
    return quantiles(ms, n=20, method="inclusive")[18] if len(ms) > 1 else ms[0] if ms else 0.0


def compute_baseline(windows: Sequence[Window]) -> Baseline:
    """Median of the stable version's first windows. Median, so one odd window cannot skew it."""
    usable = [w for w in windows if w.requests > 0]
    if not usable:
        raise ValueError("Cannot compute a baseline without any windows that have requests.")
    return Baseline(p95_ms=median(w.p95_ms for w in usable), error_rate=median(w.error_rate for w in usable))


def error_limit(baseline: Baseline, cfg: PolicyConfig) -> float:
    if not cfg.error_margin:
        return cfg.error_rate_limit
    return max(cfg.error_rate_limit, baseline.error_rate + cfg.error_margin)


def latency_limit(baseline: Baseline, cfg: PolicyConfig) -> float:
    return max(cfg.latency_multiple * baseline.p95_ms, cfg.latency_floor_ms)


@dataclass(frozen=True)
class Verdict:
    status: Literal["healthy", "breach", "no_data"]
    reasons: tuple[str, ...]


def judge_window(window: Window, baseline: Baseline, cfg: PolicyConfig) -> Verdict:
    if window.requests < cfg.min_requests:
        return Verdict("no_data", (f"Only {window.requests} requests in the window, so it was not judged.",))

    reasons: list[str] = []
    if window.error_rate > (most := error_limit(baseline, cfg)):
        reasons.append(f"Error rate {window.error_rate:.1%} is above the {most:.0%} limit.")
    if window.p95_ms > (slowest := latency_limit(baseline, cfg)):
        reasons.append(
            f"p95 latency {window.p95_ms:.0f} ms is above {slowest:.0f} ms "
            f"({cfg.latency_multiple:g}x the {baseline.p95_ms:.0f} ms baseline, floor {cfg.latency_floor_ms:.0f} ms)."
        )
    if reasons:
        return Verdict("breach", tuple(reasons))
    return Verdict("healthy", ("Error rate and p95 latency are within limits.",))

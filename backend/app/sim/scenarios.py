"""Named scenarios. Each says what happens, and what the right outcome is."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .faults import FaultProfile

Outcome = Literal["none", "dismissed", "resolved", "unresolved"]


@dataclass(frozen=True)
class Scenario:
    name: str
    title: str
    description: str
    fault: FaultProfile
    expected_outcome: Outcome
    total_windows: int = 30
    deploy_window: int = 6  # v2 is released at the start of this window (after the baseline)

    @property
    def expects_rollback(self) -> bool:
        return self.expected_outcome in ("resolved", "unresolved")


_D = 6  # deploy window shared by the scenarios below

SCENARIOS: dict[str, Scenario] = {
    s.name: s
    for s in (
        Scenario(
            "healthy",
            "Healthy release",
            "v2 ships with no fault. Nothing should happen.",
            FaultProfile("none"),
            "none",
        ),
        Scenario(
            "hard_fault",
            "Hard fault",
            "v2 starts well, then adds 800 ms latency and 20% errors. The guardian should roll back and verify.",
            FaultProfile("hard", start_window=_D + 2),
            "resolved",
        ),
        Scenario(
            "hung_release",
            "Hung release",
            "v2 starts well, then stops answering. Requests time out, and each timeout counts as an error.",
            FaultProfile("hang", start_window=_D + 2, extra_latency_ms=60_000, error_rate=0.0),
            "resolved",
        ),
        Scenario(
            "slow_burn",
            "Slow burn",
            "v2 degrades gradually over eight windows. Detection takes longer, but rollback should still happen.",
            FaultProfile(
                "slow_burn", start_window=_D + 2, extra_latency_ms=700, error_rate=0.12, ramp_windows=8
            ),
            "resolved",
        ),
        Scenario(
            "flapping_fault",
            "Flapping fault",
            "v2 is bad for two windows, fine for one, and repeats. A fault that keeps coming back should still be rolled back.",
            FaultProfile("flapping", start_window=_D + 2, on_windows=2, off_windows=1),
            "resolved",
        ),
        Scenario(
            "transient_spike",
            "Transient spike",
            "One bad window, then v2 recovers by itself. It must NOT trigger a rollback.",
            FaultProfile(
                "transient_spike",
                start_window=_D + 2,
                extra_latency_ms=1200,
                error_rate=0.4,
                duration_windows=1,
            ),
            "dismissed",
        ),
        Scenario(
            "longer_blip",
            "Longer blip",
            "Two bad windows in a row, then v2 recovers by itself. It must NOT trigger a rollback either.",
            FaultProfile(
                "transient_spike",
                start_window=_D + 2,
                extra_latency_ms=1200,
                error_rate=0.4,
                duration_windows=2,
            ),
            "dismissed",
        ),
        Scenario(
            "fault_in_both_versions",
            "Fault in both versions",
            "Both versions degrade, so rolling back cannot help. Recovery must NOT be reported as verified.",
            FaultProfile("both_versions", start_window=_D + 2, affects=("v1", "v2")),
            "unresolved",
        ),
        Scenario(
            "traffic_shift",
            "Unusual traffic, healthy service",
            "Request volume drops sharply. The anomaly score may rise, but thresholds are fine, so nothing happens.",
            FaultProfile(
                "traffic_shift",
                start_window=_D + 2,
                duration_windows=8,
                request_multiplier=0.4,
                affects=("v1", "v2"),
            ),
            "none",
        ),
    )
}


def get_scenario(name: str) -> Scenario:
    try:
        return SCENARIOS[name]
    except KeyError:
        raise KeyError(f"Unknown scenario '{name}'. Available: {', '.join(SCENARIOS)}.") from None

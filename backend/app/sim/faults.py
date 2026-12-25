"""Scripted faults. A fault is data: when it starts, how it behaves, which versions it hits."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Effect:
    extra_latency_ms: float = 0.0
    extra_error_rate: float = 0.0
    request_multiplier: float = 1.0


@dataclass(frozen=True)
class FaultProfile:
    kind: str  # none | hard | hang | flapping | slow_burn | transient_spike | both_versions | traffic_shift
    start_window: int = 0
    extra_latency_ms: float = 800.0
    error_rate: float = 0.20
    duration_windows: int | None = None  # None means it never ends by itself
    ramp_windows: int = 0  # slow burn: windows to reach full strength
    on_windows: int = 0  # flapping: windows the fault lasts each time...
    off_windows: int = 0  # ...and windows it goes away for. 0 means it does not come and go
    affects: tuple[str, ...] = ("v2",)
    request_multiplier: float = 1.0  # traffic_shift only

    @property
    def harmful(self) -> bool:
        """True for faults that really hurt users. A traffic shift is unusual but harmless."""
        return self.kind not in ("none", "traffic_shift")

    def is_active(self, window_index: int) -> bool:
        if self.kind == "none" or window_index < self.start_window:
            return False
        since = window_index - self.start_window
        if self.off_windows and since % (self.on_windows + self.off_windows) >= self.on_windows:
            return False
        return self.duration_windows is None or since < self.duration_windows

    def effect(self, version: str, window_index: int) -> Effect:
        if not self.is_active(window_index) or version not in self.affects:
            return Effect()
        if self.kind == "traffic_shift":
            return Effect(request_multiplier=self.request_multiplier)
        strength = 1.0
        if self.ramp_windows:
            strength = min(1.0, (window_index - self.start_window + 1) / self.ramp_windows)
        return Effect(self.extra_latency_ms * strength, self.error_rate * strength)

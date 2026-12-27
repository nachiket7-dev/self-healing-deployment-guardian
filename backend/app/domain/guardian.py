"""The controller logic: window in, decision out.

`Guardian.observe` applies the health policy and the state machine. It asks for a rollback by
returning `action="rollback"`; whoever owns the router performs it, then calls `confirm_rollback`.
The anomaly score is recorded on the decision but is never read by any transition.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from .policy import Baseline, PolicyConfig, Verdict, Window, judge_window
from .router import STABLE_VERSION
from .state_machine import Event, IllegalTransition, State, apply

if TYPE_CHECKING:  # the guardian must work, and start fast, where scikit-learn is not installed
    from .anomaly import AnomalyScorer


@dataclass(frozen=True)
class TimelineEvent:
    window_index: int
    t_s: float
    kind: str
    label: str
    reason: str = ""


@dataclass
class Decision:
    window: Window
    verdict: Verdict
    state_before: State
    state_after: State
    action: Literal["none", "rollback"] = "none"
    reasons: list[str] = field(default_factory=list)
    events: list[TimelineEvent] = field(default_factory=list)
    anomaly_score: float | None = None
    disagreement: str | None = None
    rejected: list[str] = field(default_factory=list)


class Guardian:
    def __init__(self, cfg: PolicyConfig, baseline: Baseline, scorer: AnomalyScorer | None = None):
        self.cfg = cfg
        self.baseline = baseline
        self.scorer = scorer
        self.state = State.HEALTHY
        self._prev: Window | None = None
        self._recent: deque[bool] = deque(maxlen=cfg.flap_span)  # judged windows, True if breaching
        self._quiet = 0
        self._bad = 0
        self._good = 0
        self._verify_seen = 0
        self._verify_good = 0

    # -- helpers ---------------------------------------------------------------------------
    def _step(self, event: Event, d: Decision) -> bool:
        try:
            self.state = apply(self.state, event)
            return True
        except IllegalTransition as err:
            d.rejected.append(str(err))
            return False

    def _event(self, d: Decision, kind: str, label: str, reason: str = "") -> None:
        d.events.append(TimelineEvent(d.window.index, d.window.t_end_s, kind, label, reason))

    def _advisory(self, w: Window, verdict: Verdict) -> tuple[float | None, str | None]:
        score = None
        if self.scorer is not None:
            try:
                score = self.scorer.score(w, self._prev)
            except Exception:
                score = None
        if score is None:
            return None, None
        high = score >= self.cfg.anomaly_high
        if high and verdict.status == "healthy":
            return score, "anomaly_high_thresholds_ok"
        if not high and verdict.status == "breach":
            return score, "thresholds_breach_anomaly_low"
        return score, None

    # -- main entry point ------------------------------------------------------------------
    def observe(self, w: Window, trouble: Sequence[str] = ()) -> Decision:
        """`trouble` names single routes that are beyond their limits (see routes.py). They make a window bad even if
        it looks fine on average."""
        cfg = self.cfg
        verdict = judge_window(w, self.baseline, cfg)
        if trouble:
            verdict = Verdict("breach", (*(verdict.reasons if verdict.status == "breach" else ()), *trouble))
        d = Decision(window=w, verdict=verdict, state_before=self.state, state_after=self.state)
        d.reasons = list(verdict.reasons)
        d.anomaly_score, d.disagreement = self._advisory(w, verdict)  # recorded, never used below
        self._prev = w
        before = self.state

        if verdict.status == "no_data":
            self._on_no_data(d)
            self._verify_tick(d, good=None)
        else:
            self._quiet = 0
            breach = verdict.status == "breach"
            self._recent.append(breach)
            if self._step(Event.BREACH if breach else Event.GOOD, d):
                if breach:
                    self._on_breach(d, before)
                else:
                    self._on_good(d)
                if self.state == State.VERIFYING and w.version != STABLE_VERSION:
                    # Requests already on their way when the router switched. They say nothing about v1.
                    d.reasons.append(f"Served by {w.version}, so it does not count towards recovery.")
                    self._verify_tick(d, good=None)
                else:
                    self._verify_tick(d, good=not breach)

        d.state_after = self.state
        return d

    def _on_no_data(self, d: Decision) -> None:
        """Say once that the guardian cannot see. Quiet traffic is not a fault, so nothing is done."""
        self._quiet += 1
        if self._quiet == self.cfg.no_signal_windows and self.state != State.UNRESOLVED:
            reason = (
                f"{self._quiet} windows in a row had fewer than {self.cfg.min_requests} requests. "
                "Quiet traffic is not a fault, so nothing was done."
            )
            self._event(d, "no_signal", "Too little traffic to judge", reason)

    def _on_breach(self, d: Decision, before: State) -> None:
        self._good = 0
        if self.state == State.SUSPECT:
            self._bad += 1
            if before in (State.HEALTHY, State.RESOLVED):
                self._event(d, "suspect", "Breach seen, watching", " ".join(d.verdict.reasons))
            reason = self._sustained()
            if reason and d.window.version == STABLE_VERSION:
                if self._step(Event.NO_SAFE_TARGET, d):
                    reason += f" {STABLE_VERSION} was already serving, so there is nothing to roll back to."
                    d.reasons.append(reason)
                    label = f"{STABLE_VERSION} is failing and nothing is safer, needs a person"
                    self._event(d, "unresolved", label, reason)
            elif reason and self._step(Event.SUSTAINED_BREACH, d):
                d.action = "rollback"
                d.reasons.append(reason)
                self._event(d, "rollback_decided", "Sustained breach, rolling back", reason)

    def _sustained(self) -> str | None:
        """Why the breach counts as sustained, or None if it does not yet."""
        cfg = self.cfg
        if self._bad >= cfg.breach_windows:
            return f"{self._bad} breaching windows in a row (limit {cfg.breach_windows})."
        if (count := sum(self._recent)) >= cfg.flap_breaches:
            return (
                f"{count} of the last {len(self._recent)} judged windows breached "
                f"(limit {cfg.flap_breaches} of {cfg.flap_span})."
            )
        return None

    def _on_good(self, d: Decision) -> None:
        self._bad = 0
        if self.state == State.SUSPECT:
            self._good += 1
            if self._good >= self.cfg.clear_windows and self._step(Event.CLEARED, d):
                self._good = 0
                reason = f"{self.cfg.clear_windows} healthy windows in a row. No rollback was needed."
                self._event(d, "cleared", "Back to healthy", reason)
        elif self.state in (State.HEALTHY, State.RESOLVED):
            self._good = 0

    def _verify_tick(self, d: Decision, good: bool | None) -> None:
        if self.state != State.VERIFYING:
            return
        self._verify_seen += 1
        if good is True:
            self._verify_good += 1
        elif good is False:
            self._verify_good = 0
        if self._verify_good >= self.cfg.verify_windows and self._step(Event.VERIFIED, d):
            reason = f"{self.cfg.verify_windows} healthy windows in a row from {d.window.version}."
            self._event(d, "resolved", "Recovery verified, incident resolved", reason)
            self._recent.clear()  # the next incident is judged on its own windows
        elif self._verify_seen >= self.cfg.verify_timeout_windows and self._step(Event.VERIFY_TIMEOUT, d):
            reason = f"No {self.cfg.verify_windows} healthy windows in a row within {self.cfg.verify_timeout_windows}."
            self._event(d, "unresolved", "Recovery not verified, needs a person", reason)

    def confirm_rollback(self, d: Decision, to_version: str) -> None:
        """Call after the router has actually been switched. Moves Rollback to Verifying."""
        if self._step(Event.ROLLED_BACK, d):
            self._recent.clear()
            self._verify_seen = 0
            self._verify_good = 0
            self._bad = 0
            self._good = 0
            self._event(d, "rolled_back", f"Traffic switched back to {to_version}", "Now verifying recovery.")
            d.state_after = self.state

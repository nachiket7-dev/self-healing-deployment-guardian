"""Runs a scenario end to end and summarises it. Shared by the virtual and live modes."""

from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from .domain.anomaly import AnomalyScorer
from .domain.guardian import Decision, Guardian, TimelineEvent
from .domain.policy import Baseline, PolicyConfig, Verdict, Window, compute_baseline
from .domain.router import Router
from .domain.state_machine import State
from .sim.scenarios import SCENARIOS, Scenario
from .sim.virtual import VirtualWorld, WorldConfig

# From best to worst. A run reports its worst incident, so a later failure is never hidden by an earlier success.
OUTCOME_ORDER = ("none", "dismissed", "resolved", "open", "unresolved")


@dataclass
class Incident:
    number: int
    opened_window: int
    opened_t_s: float
    closed_window: int | None = None
    closed_t_s: float | None = None
    outcome: str = "open"  # open | dismissed | resolved | unresolved
    rolled_back: bool = False


@dataclass
class Summary:
    outcome: str  # none | dismissed | resolved | unresolved | open
    rolled_back: bool
    false_rollback: bool
    fault_start_s: float | None
    first_breach_delay_s: float | None
    detection_delay_s: float | None  # fault start to the confirmed (sustained) breach
    time_to_recovery_s: float | None  # rollback decision to verified recovery
    windows: int
    anomaly_first_alert_delay_s: float | None
    anomaly_false_alert_windows: int


@dataclass
class RunResult:
    scenario: Scenario
    seed: int
    mode: str
    cfg: PolicyConfig
    baseline: Baseline | None  # None in a progress report from before it is known
    decisions: list[Decision]
    events: list[TimelineEvent]
    incidents: list[Incident]
    summary: Summary
    incident_of_event: list[int | None] = field(default_factory=list)
    time_scale: float = 1.0  # below 1, the clock and every latency were shrunk by this much


def baseline_decision(w: Window) -> Decision:
    verdict = Verdict("healthy", ("Baseline window: used to learn normal behaviour, not judged.",))
    return Decision(
        window=w,
        verdict=verdict,
        state_before=State.HEALTHY,
        state_after=State.HEALTHY,
        reasons=list(verdict.reasons),
    )


@lru_cache(maxsize=8)
def default_scorer(cfg: PolicyConfig, world: WorldConfig) -> AnomalyScorer:
    """Train on healthy windows from the 'healthy' scenario over a few seeds not used for evaluation."""
    healthy = SCENARIOS["healthy"]
    rows: list[Window] = []
    for seed in range(100, 110):
        vw = VirtualWorld(healthy, seed, cfg, world)
        rows += [
            vw.window(i, "v1" if i < healthy.deploy_window else "v2") for i in range(healthy.total_windows)
        ]
    return AnomalyScorer(cfg.window_seconds).fit(rows)


def _build_incidents(
    decisions: Sequence[Decision],
) -> tuple[list[Incident], list[TimelineEvent], list[int | None]]:
    incidents: list[Incident] = []
    events: list[TimelineEvent] = []
    owners: list[int | None] = []
    current: Incident | None = None
    for d in decisions:
        for e in d.events:
            if e.kind == "suspect":
                current = Incident(len(incidents) + 1, e.window_index, e.t_s)
                incidents.append(current)
            if current is not None:
                if e.kind == "rollback_decided":
                    current.rolled_back = True
                if e.kind in ("cleared", "resolved", "unresolved"):
                    current.closed_window, current.closed_t_s = e.window_index, e.t_s
                    current.outcome = "dismissed" if e.kind == "cleared" else e.kind
            events.append(e)
            owners.append(current.number if current else None)
            if current is not None and current.outcome != "open":
                current = None
    return incidents, events, owners


def _summarise(
    scenario: Scenario, cfg: PolicyConfig, decisions: Sequence[Decision], incidents: Sequence[Incident]
) -> Summary:
    fault = scenario.fault
    start_s = fault.start_window * cfg.window_seconds if fault.harmful else None
    rollback = next((d for d in decisions if d.action == "rollback"), None)
    resolved = next((e for d in decisions for e in d.events if e.kind == "resolved"), None)
    first_breach = next(
        (
            d
            for d in decisions
            if fault.harmful and d.window.index >= fault.start_window and d.verdict.status == "breach"
        ),
        None,
    )
    scored = [d for d in decisions if d.anomaly_score is not None]
    high = [d for d in scored if d.anomaly_score >= cfg.anomaly_high]
    first_alert = next((d for d in high if fault.harmful and d.window.index >= fault.start_window), None)
    outcome = max((i.outcome for i in incidents), key=OUTCOME_ORDER.index, default="none")
    rolled_back = rollback is not None
    return Summary(
        outcome=outcome,
        rolled_back=rolled_back,
        false_rollback=rolled_back and not scenario.expects_rollback,
        fault_start_s=start_s,
        first_breach_delay_s=(first_breach.window.t_end_s - start_s)
        if first_breach and start_s is not None
        else None,
        detection_delay_s=(rollback.window.t_end_s - start_s) if rollback and start_s is not None else None,
        time_to_recovery_s=(resolved.t_s - rollback.window.t_end_s) if resolved and rollback else None,
        windows=len(decisions),
        anomaly_first_alert_delay_s=(first_alert.window.t_end_s - start_s)
        if first_alert and start_s is not None
        else None,
        anomaly_false_alert_windows=sum(
            1 for d in high if not (fault.harmful and fault.is_active(d.window.index))
        ),
    )


def finalize(
    scenario: Scenario,
    seed: int,
    mode: str,
    cfg: PolicyConfig,
    baseline: Baseline | None,
    decisions: list[Decision],
    run_events: list[TimelineEvent],
    time_scale: float = 1.0,
) -> RunResult:
    """Summarise the windows so far. Leaves out run-level events that have not been reached yet."""
    run_events = [e for e in run_events if e.window_index < len(decisions)]
    incidents, decision_events, owners = _build_incidents(decisions)
    events = sorted([*run_events, *decision_events], key=lambda e: (e.window_index, e.t_s))
    owner_by_event = {id(e): o for e, o in zip(decision_events, owners, strict=True)}
    return RunResult(
        scenario=scenario,
        seed=seed,
        mode=mode,
        cfg=cfg,
        baseline=baseline,
        decisions=decisions,
        events=events,
        incidents=incidents,
        summary=_summarise(scenario, cfg, decisions, incidents),
        incident_of_event=[owner_by_event.get(id(e)) for e in events],
        time_scale=time_scale,
    )


def run_events(scenario: Scenario, cfg: PolicyConfig) -> list[TimelineEvent]:
    """Run-level events that are not decisions: the deploy, and the fault's ground-truth start."""
    ev = [
        TimelineEvent(
            scenario.deploy_window,
            scenario.deploy_window * cfg.window_seconds,
            "deployed",
            "v2 released next to v1",
            "Traffic now goes to v2.",
        )
    ]
    if scenario.fault.kind != "none":
        label = (
            "Fault injected (ground truth)"
            if scenario.fault.harmful
            else "Unusual traffic begins (ground truth)"
        )
        ev.append(
            TimelineEvent(
                scenario.fault.start_window,
                scenario.fault.start_window * cfg.window_seconds,
                "fault_started" if scenario.fault.harmful else "unusual_traffic",
                label,
                "Known to the simulator, not to the guardian.",
            )
        )
    return ev


def run_virtual(
    scenario: Scenario,
    seed: int,
    cfg: PolicyConfig | None = None,
    world: WorldConfig | None = None,
    *,
    scorer: AnomalyScorer | None = None,
    use_anomaly: bool = True,
) -> RunResult:
    cfg = cfg or PolicyConfig()
    world = world or WorldConfig()
    vw = VirtualWorld(scenario, seed, cfg, world)
    if scorer is None and use_anomaly:
        scorer = default_scorer(cfg, world)

    baseline = compute_baseline([vw.window(i, "v1") for i in range(cfg.baseline_windows)])
    guardian = Guardian(cfg, baseline, scorer)
    router = Router("v1")
    decisions: list[Decision] = []
    for idx in range(scenario.total_windows):
        if idx == scenario.deploy_window:
            router.switch("v2")
        w = vw.window(idx, router.active)
        if idx < cfg.baseline_windows:
            decisions.append(baseline_decision(w))
            continue
        d = guardian.observe(w)
        if d.action == "rollback":
            router.switch("v1")  # sandbox only: Router refuses anything else
            guardian.confirm_rollback(d, "v1")
        decisions.append(d)
    return finalize(scenario, seed, "virtual", cfg, baseline, decisions, run_events(scenario, cfg))


def _agg(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0, "mean": None, "sd": None}
    return {"n": len(values), "mean": statistics.fmean(values), "sd": statistics.pstdev(values)}


def evaluate_scenario(
    scenario: Scenario,
    seeds: Sequence[int],
    cfg: PolicyConfig | None = None,
    world: WorldConfig | None = None,
    scorer: AnomalyScorer | None = None,
    use_anomaly: bool = True,
) -> dict[str, Any]:
    runs = [run_virtual(scenario, s, cfg, world, scorer=scorer, use_anomaly=use_anomaly) for s in seeds]
    sums = [r.summary for r in runs]
    pick = lambda attr: [v for s in sums if (v := getattr(s, attr)) is not None]  # noqa: E731
    return {
        "scenario": scenario.name,
        "title": scenario.title,
        "expected_outcome": scenario.expected_outcome,
        "seeds": len(runs),
        "outcomes": dict(Counter(s.outcome for s in sums)),
        "rollbacks": sum(s.rolled_back for s in sums),
        "false_rollbacks": sum(s.false_rollback for s in sums),
        "first_breach_delay_s": _agg(pick("first_breach_delay_s")),
        "detection_delay_s": _agg(pick("detection_delay_s")),
        "time_to_recovery_s": _agg(pick("time_to_recovery_s")),
        "anomaly_first_alert_delay_s": _agg(pick("anomaly_first_alert_delay_s")),
        "anomaly_false_alert_windows": _agg([float(s.anomaly_false_alert_windows) for s in sums]),
        "matches_expected": sum(s.outcome == scenario.expected_outcome for s in sums),
    }

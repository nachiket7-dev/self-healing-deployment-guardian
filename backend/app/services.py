"""Saving and reading runs."""

from __future__ import annotations

from dataclasses import asdict

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .clock import utcnow
from .domain.policy import PolicyConfig
from .orm import EventRow, IncidentRow, RunRow, WindowRow
from .runner import RunResult, finalize
from .sim.scenarios import Scenario


class NotFound(Exception):
    pass


# running -> finished, or failed (the live run broke), or interrupted (the backend stopped while it was going)
STATUSES = ("running", "finished", "failed", "interrupted")


def _new_row(r: RunResult, status: str) -> RunRow:
    row = RunRow(
        scenario=r.scenario.name,
        seed=r.seed,
        mode=r.mode,
        created_at=utcnow(),
        config=asdict(r.cfg),
        status=status,
        time_scale=r.time_scale,
    )
    _fill(row, r)
    return row


def _fill(row: RunRow, r: RunResult) -> None:
    """Copy a result into its row. For a run that is still going, only the new windows are added."""
    row.outcome = r.summary.outcome
    row.summary = asdict(r.summary)
    row.baseline = asdict(r.baseline) if r.baseline else None
    for i, d in enumerate(r.decisions[len(row.windows) :], start=len(row.windows)):
        w = d.window
        row.windows.append(
            WindowRow(
                idx=w.index,
                version=w.version,
                t_start_s=w.t_start_s,
                t_end_s=w.t_end_s,
                requests=w.requests,
                error_rate=w.error_rate,
                p50_ms=w.p50_ms,
                p95_ms=w.p95_ms,
                verdict=d.verdict.status,
                reasons=d.reasons,
                state_before=str(d.state_before),
                state_after=str(d.state_after),
                action=d.action,
                anomaly_score=d.anomaly_score,
                disagreement=d.disagreement,
                judged=i >= r.cfg.baseline_windows,
            )
        )
    row.incidents = [
        IncidentRow(
            number=inc.number,
            outcome=inc.outcome,
            rolled_back=inc.rolled_back,
            opened_window=inc.opened_window,
            opened_t_s=inc.opened_t_s,
            closed_window=inc.closed_window,
            closed_t_s=inc.closed_t_s,
        )
        for inc in r.incidents
    ]
    row.events = [
        EventRow(
            seq=seq,
            incident=owner,
            window_index=e.window_index,
            t_s=e.t_s,
            kind=e.kind,
            label=e.label,
            reason=e.reason,
        )
        for seq, (e, owner) in enumerate(zip(r.events, r.incident_of_event, strict=True))
    ]


def save_run(db: Session, r: RunResult) -> RunRow:
    """Save a run that is over."""
    row = _new_row(r, "finished")
    db.add(row)
    db.commit()
    return row


def start_run(db: Session, scenario: Scenario, seed: int, cfg: PolicyConfig, time_scale: float) -> RunRow:
    """Save a live run that is about to start, with nothing in it yet."""
    row = _new_row(finalize(scenario, seed, "live", cfg, None, [], [], time_scale), "running")
    db.add(row)
    db.commit()
    return row


def save_progress(db: Session, run_id: int, r: RunResult) -> None:
    _fill(get_run(db, run_id), r)
    db.commit()


def end_run(db: Session, run_id: int, status: str, error: str | None) -> None:
    row = get_run(db, run_id)
    row.status, row.error = status, error and error[:400]
    db.commit()


def mark_interrupted(db: Session) -> None:
    """On start: nothing can still be running, so whatever says so was cut off by a crash."""
    db.execute(update(RunRow).where(RunRow.status == "running").values(status="interrupted"))
    db.commit()


def get_run(db: Session, run_id: int) -> RunRow:
    row = db.scalars(select(RunRow).where(RunRow.id == run_id)).first()
    if row is None:
        raise NotFound(f"Run {run_id} does not exist.")
    # A live run may grow while it is read. In this order, nothing is shown before the window it happened in.
    for part in ("events", "incidents", "windows"):
        getattr(row, part)
    return row


def list_runs(db: Session) -> list[RunRow]:
    return list(db.scalars(select(RunRow).order_by(RunRow.id.desc())).all())


def list_incidents(db: Session) -> list[tuple[IncidentRow, RunRow]]:
    rows = db.execute(
        select(IncidentRow, RunRow)
        .join(RunRow, RunRow.id == IncidentRow.run_id)
        .order_by(IncidentRow.id.desc())
    ).all()
    return [(i, r) for i, r in rows]


def reset(db: Session) -> None:
    for table in (EventRow, IncidentRow, WindowRow, RunRow):
        db.execute(delete(table))
    db.commit()

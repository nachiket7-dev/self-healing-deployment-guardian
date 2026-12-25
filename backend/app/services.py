"""Saving and reading runs."""

from __future__ import annotations

from dataclasses import asdict

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from .clock import utcnow
from .orm import EventRow, IncidentRow, RunRow, WindowRow
from .runner import RunResult


class NotFound(Exception):
    pass


def save_run(db: Session, r: RunResult) -> RunRow:
    row = RunRow(
        scenario=r.scenario.name,
        seed=r.seed,
        mode=r.mode,
        created_at=utcnow(),
        outcome=r.summary.outcome,
        summary=asdict(r.summary),
        baseline=asdict(r.baseline),
        config=asdict(r.cfg),
    )
    for i, d in enumerate(r.decisions):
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
    for inc in r.incidents:
        row.incidents.append(
            IncidentRow(
                number=inc.number,
                outcome=inc.outcome,
                rolled_back=inc.rolled_back,
                opened_window=inc.opened_window,
                opened_t_s=inc.opened_t_s,
                closed_window=inc.closed_window,
                closed_t_s=inc.closed_t_s,
            )
        )
    for seq, (e, owner) in enumerate(zip(r.events, r.incident_of_event, strict=True)):
        row.events.append(
            EventRow(
                seq=seq,
                incident=owner,
                window_index=e.window_index,
                t_s=e.t_s,
                kind=e.kind,
                label=e.label,
                reason=e.reason,
            )
        )
    db.add(row)
    db.commit()
    return row


def get_run(db: Session, run_id: int) -> RunRow:
    row = db.scalars(
        select(RunRow)
        .where(RunRow.id == run_id)
        .options(selectinload(RunRow.windows), selectinload(RunRow.incidents), selectinload(RunRow.events))
    ).first()
    if row is None:
        raise NotFound(f"Run {run_id} does not exist.")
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

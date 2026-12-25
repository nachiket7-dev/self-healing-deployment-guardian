from __future__ import annotations

from ..orm import IncidentRow, RunRow
from ..schemas import EventOut, IncidentListItem, IncidentOut, RunDetailOut, RunOut, WindowOut
from ..sim.scenarios import SCENARIOS


def run_out(row: RunRow) -> RunOut:
    sc = SCENARIOS[row.scenario]
    return RunOut(
        id=row.id,
        scenario=row.scenario,
        title=sc.title,
        seed=row.seed,
        mode=row.mode,
        created_at=row.created_at,
        outcome=row.outcome,
        expected_outcome=sc.expected_outcome,
        matches_expected=row.outcome == sc.expected_outcome if row.status == "finished" else None,
        status=row.status,
        time_scale=row.time_scale,
        error=row.error,
        summary=row.summary,
    )


def run_detail(row: RunRow) -> RunDetailOut:
    sc = SCENARIOS[row.scenario]
    return RunDetailOut(
        **run_out(row).model_dump(),
        description=sc.description,
        baseline=row.baseline,
        config=row.config,
        fault_start_window=sc.fault.start_window if sc.fault.kind != "none" else None,
        deploy_window=sc.deploy_window,
        total_windows=sc.total_windows,
        windows=[WindowOut(**{c: getattr(w, c) for c in WindowOut.model_fields}) for w in row.windows],
        events=[EventOut(**{c: getattr(e, c) for c in EventOut.model_fields}) for e in row.events],
        incidents=[
            IncidentOut(**{c: getattr(i, c) for c in IncidentOut.model_fields}) for i in row.incidents
        ],
    )


def incident_item(inc: IncidentRow, run: RunRow) -> IncidentListItem:
    return IncidentListItem(
        run_id=run.id,
        scenario=run.scenario,
        title=SCENARIOS[run.scenario].title,
        number=inc.number,
        outcome=inc.outcome,
        rolled_back=inc.rolled_back,
        opened_t_s=inc.opened_t_s,
        closed_t_s=inc.closed_t_s,
        seed=run.seed,
        mode=run.mode,
        time_scale=run.time_scale,
        status=run.status,
    )

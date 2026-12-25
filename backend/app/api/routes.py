from __future__ import annotations

from dataclasses import asdict, replace
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from ..db import get_session
from ..domain.policy import TUNABLE, PolicyConfig
from ..runner import evaluate_scenario, run_virtual
from ..schemas import (
    EvaluateRequest,
    EvaluationOut,
    IncidentListItem,
    RunDetailOut,
    RunOut,
    RunRequest,
    ScenarioOut,
    TunableOut,
)
from ..services import NotFound, get_run, list_incidents, list_runs, reset, save_run
from ..sim.scenarios import SCENARIOS, get_scenario
from .serializers import incident_item, run_detail, run_out

router = APIRouter()
DB = Annotated[Session, Depends(get_session)]


def _scenario(name: str):
    try:
        return get_scenario(name)
    except KeyError as err:
        raise NotFound(str(err)) from err


@router.get("/scenarios", response_model=list[ScenarioOut], tags=["scenarios"])
def scenarios() -> list[ScenarioOut]:
    return [
        ScenarioOut(
            name=s.name,
            title=s.title,
            description=s.description,
            expected_outcome=s.expected_outcome,
            total_windows=s.total_windows,
            deploy_window=s.deploy_window,
            fault_kind=s.fault.kind,
            fault_start_window=s.fault.start_window,
        )
        for s in SCENARIOS.values()
    ]


@router.get("/config", tags=["scenarios"])
def config() -> dict:
    """The policy numbers the controller uses. One place, so the UI and tests agree."""
    return asdict(PolicyConfig())


@router.get("/config/tunable", response_model=list[TunableOut], tags=["evaluation"])
def tunable() -> list[TunableOut]:
    """The rules `POST /evaluate` accepts other values for, with their defaults and limits."""
    defaults = asdict(PolicyConfig())
    return [
        TunableOut(name=n, default=defaults[n], min=low, max=high, whole=isinstance(defaults[n], int))
        for n, (low, high) in TUNABLE.items()
    ]


@router.post("/runs", response_model=RunDetailOut, tags=["runs"])
def create_run(body: RunRequest, db: DB, request: Request, response: Response) -> RunDetailOut:
    scenario = _scenario(body.scenario)
    if body.mode == "live":
        row = request.app.state.live.start(scenario, body.seed, use_anomaly=body.anomaly)
        response.status_code = status.HTTP_202_ACCEPTED
        return run_detail(get_run(db, row.id))
    return run_detail(save_run(db, run_virtual(scenario, body.seed, use_anomaly=body.anomaly)))


@router.get("/runs", response_model=list[RunOut], tags=["runs"])
def runs(db: DB) -> list[RunOut]:
    return [run_out(r) for r in list_runs(db)]


@router.get("/runs/{run_id}", response_model=RunDetailOut, tags=["runs"])
def read_run(run_id: int, db: DB) -> RunDetailOut:
    return run_detail(get_run(db, run_id))


@router.get("/incidents", response_model=list[IncidentListItem], tags=["runs"])
def incidents(db: DB) -> list[IncidentListItem]:
    return [incident_item(i, r) for i, r in list_incidents(db)]


@router.post("/evaluate", response_model=EvaluationOut, tags=["evaluation"])
def evaluate(body: EvaluateRequest) -> EvaluationOut:
    """Run every chosen scenario over N seeds in virtual time. Nothing is stored, and `config` changes this table only."""
    cfg = replace(PolicyConfig(), **(body.config.model_dump() if body.config else {}))
    names = body.scenarios or list(SCENARIOS)
    rows = [evaluate_scenario(_scenario(n), range(body.seeds), cfg, use_anomaly=body.anomaly) for n in names]
    return EvaluationOut(seeds=body.seeds, rows=rows, config=asdict(cfg))


@router.post("/reset", tags=["runs"])
def reset_data(db: DB, request: Request) -> dict[str, str]:
    request.app.state.live.ensure_idle()  # or it would delete the run being written
    reset(db)
    return {"status": "ok"}

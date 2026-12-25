"""Request and response shapes. The frontend mirrors these in frontend/src/lib/types.ts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model

from .domain.policy import TUNABLE, PolicyConfig

MAX_SEED = 2**31 - 1  # what the database column holds


class RunRequest(BaseModel):
    scenario: str
    seed: int = Field(42, ge=0, le=MAX_SEED)
    mode: Literal["virtual", "live"] = Field(
        "virtual",
        description="A live run answers 202 at once and fills in while it goes. Read it again to follow it.",
    )
    anomaly: bool = Field(True, description="Show the advisory anomaly score. Thresholds decide either way.")


# One optional field per tunable rule, with its type and range taken from the policy itself.
PolicyOverrides = create_model(
    "PolicyOverrides",
    __config__=ConfigDict(extra="forbid"),
    **{
        name: (type(getattr(PolicyConfig, name)), Field(getattr(PolicyConfig, name), ge=low, le=high))
        for name, (low, high) in TUNABLE.items()
    },
)


class EvaluateRequest(BaseModel):
    seeds: int = Field(20, ge=1, le=200)
    scenarios: list[str] | None = None
    anomaly: bool = True
    config: PolicyOverrides | None = Field(None, description="Rules to try instead of the defaults.")


class TunableOut(BaseModel):
    name: str
    default: float
    min: float
    max: float
    whole: bool


class ScenarioOut(BaseModel):
    name: str
    title: str
    description: str
    expected_outcome: str
    total_windows: int
    deploy_window: int
    fault_kind: str
    fault_start_window: int


class WindowOut(BaseModel):
    idx: int
    version: str
    t_start_s: float
    t_end_s: float
    requests: int
    error_rate: float
    p50_ms: float
    p95_ms: float
    verdict: Literal["healthy", "breach", "no_data"]
    reasons: list[str]
    state_before: str
    state_after: str
    action: str
    anomaly_score: float | None
    disagreement: str | None
    judged: bool


class EventOut(BaseModel):
    seq: int
    incident: int | None
    window_index: int
    t_s: float
    kind: str
    label: str
    reason: str


class IncidentOut(BaseModel):
    number: int
    outcome: str
    rolled_back: bool
    opened_window: int
    opened_t_s: float
    closed_window: int | None
    closed_t_s: float | None


class RunOut(BaseModel):
    id: int
    scenario: str
    title: str
    seed: int
    mode: str
    created_at: datetime
    outcome: str
    expected_outcome: str
    matches_expected: bool | None  # null until the run has finished
    status: Literal["running", "finished", "failed", "interrupted"]
    time_scale: float  # 0.2 means the clock and every latency were shrunk to a fifth
    error: str | None
    summary: dict[str, Any]


class RunDetailOut(RunOut):
    description: str
    baseline: dict[str, float] | None  # null until the first windows have been measured
    config: dict[str, Any]
    fault_start_window: int | None
    deploy_window: int
    total_windows: int
    windows: list[WindowOut]
    events: list[EventOut]
    incidents: list[IncidentOut]


class IncidentListItem(BaseModel):
    run_id: int
    scenario: str
    title: str
    number: int
    outcome: str
    rolled_back: bool
    opened_t_s: float
    closed_t_s: float | None
    seed: int
    mode: str
    time_scale: float
    status: str


class EvaluationOut(BaseModel):
    seeds: int
    rows: list[dict[str, Any]]
    config: dict[str, Any]


class HealthOut(BaseModel):
    status: Literal["ok"]
    runs: int
    scenarios: list[str]

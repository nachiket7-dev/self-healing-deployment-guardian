"""Database tables. Changing one needs a migration in app/migrations (a test checks). Offsets are seconds from the start of a run, so live and virtual runs look alike."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class RunRow(Base):
    __tablename__ = "scenario_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario: Mapped[str] = mapped_column(String(60), index=True)
    seed: Mapped[int] = mapped_column(Integer)
    mode: Mapped[str] = mapped_column(String(16))  # virtual | live
    created_at: Mapped[datetime] = mapped_column(DateTime)
    outcome: Mapped[str] = mapped_column(String(16))
    summary: Mapped[dict[str, Any]] = mapped_column(JSON)
    baseline: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=False)  # null while it is learned
    config: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), server_default="finished")  # see services.STATUSES
    time_scale: Mapped[float] = mapped_column(Float, server_default="1")  # 0.2 means 5 s lasted 1 s
    error: Mapped[str | None] = mapped_column(String(400), nullable=True)  # why a failed run failed

    windows: Mapped[list[WindowRow]] = relationship(
        back_populates="run", order_by="WindowRow.idx", cascade="all, delete-orphan"
    )
    incidents: Mapped[list[IncidentRow]] = relationship(
        back_populates="run", order_by="IncidentRow.number", cascade="all, delete-orphan"
    )
    events: Mapped[list[EventRow]] = relationship(
        back_populates="run", order_by="EventRow.seq", cascade="all, delete-orphan"
    )


class WindowRow(Base):
    """One window plus the decision made about it (verdict, state change, anomaly score)."""

    __tablename__ = "windows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("scenario_runs.id"), index=True)
    idx: Mapped[int] = mapped_column(Integer)
    version: Mapped[str] = mapped_column(String(8))
    t_start_s: Mapped[float] = mapped_column(Float)
    t_end_s: Mapped[float] = mapped_column(Float)
    requests: Mapped[int] = mapped_column(Integer)
    error_rate: Mapped[float] = mapped_column(Float)
    p50_ms: Mapped[float] = mapped_column(Float)
    p95_ms: Mapped[float] = mapped_column(Float)
    verdict: Mapped[str] = mapped_column(String(12))
    reasons: Mapped[list[str]] = mapped_column(JSON)
    state_before: Mapped[str] = mapped_column(String(12))
    state_after: Mapped[str] = mapped_column(String(12))
    action: Mapped[str] = mapped_column(String(12))
    anomaly_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    disagreement: Mapped[str | None] = mapped_column(String(40), nullable=True)
    judged: Mapped[bool] = mapped_column(Boolean, default=True)

    run: Mapped[RunRow] = relationship(back_populates="windows")


class IncidentRow(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("scenario_runs.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    outcome: Mapped[str] = mapped_column(String(16))
    rolled_back: Mapped[bool] = mapped_column(Boolean)
    opened_window: Mapped[int] = mapped_column(Integer)
    opened_t_s: Mapped[float] = mapped_column(Float)
    closed_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    closed_t_s: Mapped[float | None] = mapped_column(Float, nullable=True)

    run: Mapped[RunRow] = relationship(back_populates="incidents")


class EventRow(Base):
    """The incident timeline: what happened, when, and the reason."""

    __tablename__ = "incident_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("scenario_runs.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    incident: Mapped[int | None] = mapped_column(Integer, nullable=True)
    window_index: Mapped[int] = mapped_column(Integer)
    t_s: Mapped[float] = mapped_column(Float)
    kind: Mapped[str] = mapped_column(String(24))
    label: Mapped[str] = mapped_column(String(120))
    reason: Mapped[str] = mapped_column(String(400))

    run: Mapped[RunRow] = relationship(back_populates="events")

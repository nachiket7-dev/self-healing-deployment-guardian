"""Everything a release leaves behind: each test request, each check, and what was said about them.

Facts are worked out from this record when they are asked for. Nothing here decides anything."""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from statistics import median, quantiles
from typing import Any, Literal

from ..domain.guardian import Decision
from ..domain.policy import Window
from ..domain.router import RELEASE_VERSION, STABLE_VERSION
from .catalog import App

SECRET = re.compile(
    r"(?i)\b(bearer\s+\S+|(?:api[_-]?key|password|passwd|secret|token)\s*[=:]\s*\S+|[a-z0-9_-]{32,})"
)


def clean(text: str, limit: int = 160) -> str:
    """One short line without control characters, and without anything that looks like a password or a key."""
    line = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return SECRET.sub("[removed]", line)[:limit]


@dataclass(frozen=True)
class Answer:
    """What came back for one test request."""

    role: str  # v1 is the version that was serving, v2 the new one
    route: str
    path: str
    ok: bool
    ms: float
    note: str = ""  # what went wrong, in the app's own words


@dataclass
class Check:
    """A few seconds of the same test requests to both versions."""

    index: int
    windows: dict[str, Window]
    answers: list[Answer]
    serving: str  # where visitors were sent during it
    visitor_got: str | None  # the version that answered one ordinary request through the router
    decision: Decision | None = None  # none while the guardian is still learning


@dataclass
class Entry:
    """One thing said in the release room."""

    seq: int
    who: Literal["guardian", "helper", "you"]
    text: str
    at_s: float
    kind: str = "note"
    facts: list[str] = field(default_factory=list)
    basis: str | None = None  # how sure an explanation is
    pending: bool = False


@dataclass(frozen=True)
class Fact:
    """Something that was recorded, with a short name so that a sentence can point to it."""

    key: str
    kind: Literal["change", "measured", "log", "check"]
    title: str
    lines: tuple[str, ...] = ()


@dataclass
class Record:
    id: int
    app: App
    version: str
    phase: str = "starting"
    outcome: str | None = None
    started: datetime = field(default_factory=lambda: datetime.now(UTC))
    checks: list[Check] = field(default_factory=list)
    thread: list[Entry] = field(default_factory=list)
    serving: str = STABLE_VERSION
    _t0: float = field(default_factory=time.monotonic)
    _said: int = 0

    # -- talking ---------------------------------------------------------------------------------------------------
    def say(self, who: Literal["guardian", "helper", "you"], text: str, **more: Any) -> Entry:
        entry = Entry(self._said, who, text, self._now(), **more)
        self._said += 1
        self.thread.append(entry)
        return entry

    def finish(self, entry: Entry, text: str, **more: Any) -> None:
        """Say how something that was under way ended. It moves to the end, so the thread stays in order of time."""
        entry.text, entry.at_s, entry.pending = text, self._now(), False
        for name, value in more.items():
            setattr(entry, name, value)
        self.thread.remove(entry)
        self.thread.append(entry)

    def _now(self) -> float:
        return round(time.monotonic() - self._t0, 1)

    def name(self, role: str) -> str:
        return self.version if role == RELEASE_VERSION else self.app.serving

    # -- facts -----------------------------------------------------------------------------------------------------
    def compared(self) -> list[Check]:
        """The checks made while the new version was serving. The rest teach what normal is, or check recovery."""
        return [c for c in self.checks if c.serving == RELEASE_VERSION]

    def facts(self) -> list[Fact]:
        return [*self._changes(), *self._measured(), *self._logs(), *self._checks()]

    def _changes(self) -> Iterable[Fact]:
        for i, change in enumerate(self.app.changes(self.version), 1):
            yield Fact(f"c{i}", "change", f"{change.file}: {change.text}", change.diff)

    def measured(self) -> dict[str, dict[str, list[Answer]]]:
        """Every answer of the compared checks, by route and then by version."""
        by_route: dict[str, dict[str, list[Answer]]] = {}
        for answer in (a for c in self.compared() for a in c.answers):
            by_route.setdefault(answer.route, {STABLE_VERSION: [], RELEASE_VERSION: []})[answer.role].append(
                answer
            )
        order = [r["route"] for r in self.app.requests]
        return {route: by_route[route] for route in order if route in by_route}

    def _measured(self) -> Iterable[Fact]:
        for i, (route, sides) in enumerate(self.measured().items(), 1):
            yield Fact(
                f"m{i}", "measured", route, tuple(f"{self.name(r)}: {summary(a)}" for r, a in sides.items())
            )

    def _logs(self) -> Iterable[Fact]:
        """The same failure many times is one line, with how often it happened and what was asked for."""
        failures: dict[tuple[str, str, str], list[str]] = {}
        for answer in (a for c in self.compared() for a in c.answers if not a.ok):
            failures.setdefault((answer.role, answer.route, answer.note), []).append(answer.path)
        for i, ((role, _, note), paths) in enumerate(failures.items(), 1):
            asked = ", ".join(sorted(Counter(paths), key=lambda p: (len(p), p))[:6])
            yield Fact(
                f"l{i}", "log", f"{self.name(role)}: {note}", (f"{times(len(paths))}, asking for {asked}",)
            )

    def _checks(self) -> Iterable[Fact]:
        for c in self.checks:
            if c.decision is None:
                continue
            both = tuple(
                f"{self.name(r)}: {summary([a for a in c.answers if a.role == r])}" for r in c.windows
            )
            verdict = {"breach": "bad", "healthy": "good", "no_data": "too few answers to judge"}
            word = verdict[c.decision.verdict.status]
            yield Fact(f"k{c.index}", "check", f"Check {c.index}: {self.name(c.serving)} was {word}", both)

    # -- for the page ----------------------------------------------------------------------------------------------
    def shown(self) -> dict:
        return {
            "id": self.id,
            "version": self.version,
            "title": self.app.releases[self.version]["title"],
            "from_version": self.app.serving,
            "serving": self.name(self.serving),
            "phase": self.phase,
            "outcome": self.outcome,
            "started_at": self.started.isoformat(timespec="seconds"),
            "windows": [self._window(c) for c in self.checks],
            "thread": [asdict(e) for e in self.thread],
            "facts": {f.key: asdict(f) for f in self.facts()},
        }

    def _window(self, c: Check) -> dict:
        d = c.decision
        state = str(d.state_after) if d else "healthy"
        return {
            "idx": c.index,
            "serving": c.serving,
            "visitor_got": c.visitor_got,
            "judged": d is not None,
            "verdict": d.verdict.status if d else "healthy",
            "state": "rollback" if d and d.action == "rollback" else state,
            "sides": {
                role: {
                    "requests": w.requests,
                    "errors": w.errors,
                    "error_rate": round(w.error_rate, 4),
                    "p95_ms": round(w.p95_ms, 1),
                }
                for role, w in c.windows.items()
            },
        }


def times(n: int) -> str:
    return {1: "once", 2: "twice"}.get(n, f"{n} times")


def p95(ms: list[float]) -> float:
    return quantiles(ms, n=20, method="inclusive")[18] if len(ms) > 1 else ms[0] if ms else 0.0


def summary(answers: list[Answer]) -> str:
    failed = sum(not a.ok for a in answers)
    middle = median([a.ms for a in answers]) if answers else 0
    return f"{failed} of {len(answers)} failed, usually answered in {middle:.0f} ms"

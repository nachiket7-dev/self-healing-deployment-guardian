"""Everything a release leaves behind: each test request, each check, what was said about them, and who decided what.

Facts are worked out from this record when they are asked for. Nothing here decides anything."""

from __future__ import annotations

import re
import secrets
import time
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from statistics import median
from typing import Any, Literal

from ..domain.guardian import Decision
from ..domain.policy import Window
from ..domain.router import RELEASE_VERSION, STABLE_VERSION
from ..domain.routes import Trouble
from .catalog import App, Change

Person = Literal["visitor", "owner"]  # nothing else about a person is written down
SECRET = re.compile(
    r"(?i)\b(bearer\s+\S+|(?:api[_-]?key|password|passwd|secret|token)\s*[=:]\s*\S+|[a-z0-9_-]{32,})"
)


PLACE = re.compile(r"\(([\w./-]+), line (\d+)\)$")  # where an error happened, if the app says so at its end
# How programs say that they miss something, or were given something in another way than they expect. Only at the very
# start of an error: whatever stands behind it is not looked at, because anybody can write a name there.
ABOUT = re.compile(
    r"^(?:\d{3} )?(?:\w+\.)*(?:"
    r"KeyError: '(\w+)'|NameError: name '(\w+)'|AttributeError: .{0,60}?has no attribute '(\w+)'"
    r"|ImportError: cannot import name '(\w+)'|ModuleNotFoundError: No module named '(\w+)"
    r"|TypeError: (\w+)\(\) |OperationalError: no such \w+: (\w+))"
)
# What a place says, or nothing, while no app answers there.
NOT_THE_APP = re.compile(r"^(?:50[234]\b|no answer \()")
# What an app says when something else did not answer it.
NO_CONNECTION = re.compile(
    r"(?i)connect(?:ion|error|timeout)|timed? ?out|unreachable|name resolution|getaddrinfo"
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
    trouble: tuple[Trouble, ...] = ()  # routes that made it bad although the average may look fine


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
class Reply:
    """An answer for the one who asked. What a stranger types is not shown to others and not saved."""

    who: Literal["guardian", "helper"]
    text: str
    kind: str = "answer"
    facts: list[str] = field(default_factory=list)
    edits: list[Fact] = field(
        default_factory=list
    )  # what somebody could change in the code, as the lines - and +


@dataclass(frozen=True)
class Early:
    """Something that went wrong before any visitor was sent to the new version."""

    role: str
    note: str
    when: str  # "while it was starting"


@dataclass
class Question:
    """Keep the new version, or not? An answer counts only for the question that it was given to."""

    id: int
    until: int  # the check before which it has to be answered
    keep: bool | None = None  # the answer


@dataclass
class Suggestion:
    """A next step that a person can say yes or no to, once. Fixed rules wrote it, also if the AI chose it."""

    id: int  # its entry in the thread
    who: Literal["guardian", "helper"]
    advice: Literal["release", "stay"]  # what was suggested. The person may do the other
    step: str  # what a yes does: "release 1.2 again without the change in book_page.py"
    version: str  # the one version that a yes releases
    why: str = ""  # the reason for what was suggested
    plan: list[str] = field(default_factory=list)  # what will happen after a yes
    answer: Literal["yes", "no", "expired"] | None = None
    led_to: int | None = None  # the release that a yes started


@dataclass(frozen=True)
class Decided:
    """One step of a release, and who decided on it. The helper is never one of these: an AI decides nothing here."""

    at_s: float
    who: Person | Literal["guardian"]
    what: str
    why: str = ""


@dataclass(frozen=True)
class Fact:
    """Something that was recorded, with a short name so that a sentence can point to it."""

    key: str
    kind: Literal["change", "code", "measured", "log", "check", "edit"]
    title: str
    lines: tuple[str, ...] = ()


@dataclass
class Record:
    app: App
    version: str
    old: str  # what visitors had when it began, and get back if it goes wrong
    every_s: float = 5.0  # between two checks
    # The moment it began, in milliseconds. That makes it unique without asking the database for a number.
    id: int = field(default_factory=lambda: time.time_ns() // 1_000_000)
    phase: str = "starting"
    outcome: str | None = None
    started: datetime = field(default_factory=lambda: datetime.now(UTC))
    checks: list[Check] = field(default_factory=list)
    early: list[Early] = field(default_factory=list)
    thread: list[Entry] = field(default_factory=list)
    serving: str = STABLE_VERSION
    question: Question | None = None
    suggestion: Suggestion | None = None
    decided: list[Decided] = field(default_factory=list)
    after: dict | None = None  # the release whose suggestion led to this one: its number, version and outcome
    slot: str | None = None  # where the new version runs, if someone kept it
    past: dict | None = None  # what was saved, for a release from before the last restart
    read: list[Fact] = field(
        default_factory=list
    )  # the code around the changes that the helper has looked at
    blamed: str | None = None  # what it came to: the name of a change, "none" or "not sure"
    # Whoever started it gets this, and may answer for it. It is not shown to others and not saved.
    ticket: str = field(default_factory=lambda: secrets.token_urlsafe(16), repr=False)
    _t0: float = field(default_factory=time.monotonic)
    _said: int = 0

    @classmethod
    def from_past(cls, app: App, shown: dict) -> Record:
        """A release as it was saved. Its single test requests are gone; what was worked out from them is there."""
        started = datetime.fromisoformat(shown["started_at"])
        ago = (datetime.now(UTC) - started).total_seconds()
        r = cls(app, shown["version"], shown["from_version"], shown["check_s"], shown["id"])
        r.phase, r.outcome, r.started, r.past = shown["phase"], shown["outcome"], started, shown
        r.thread = [Entry(**entry | {"pending": False}) for entry in shown["thread"]]
        r.serving = RELEASE_VERSION if shown["serving"] == r.version else STABLE_VERSION
        # An older guardian saved nothing of what follows.
        r.decided = [Decided(**d) for d in shown.get("decided", [])]
        r.after, r.blamed = shown.get("after"), shown.get("blamed")
        if made := shown.get("suggestion"):  # nobody can prove any more that it was made to them
            r.suggestion = Suggestion(**made | {"answer": made["answer"] or "expired"})
        r._t0, r._said = time.monotonic() - ago, 1 + max((e.seq for e in r.thread), default=-1)
        return r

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

    def decide(self, who: Person | Literal["guardian"], what: str, why: str = "") -> None:
        self.decided.append(Decided(self._now(), who, what, why))

    def _now(self) -> float:
        return round(time.monotonic() - self._t0, 1)

    def name(self, role: str) -> str:
        return self.version if role == RELEASE_VERSION else self.old

    @property
    def title(self) -> str:
        return self.past["title"] if self.past else self.app.versions[self.version]["title"]

    @property
    def without(self) -> dict | None:
        """The release that this one is without one of its changes, and the file that was left as it was."""
        return self.past.get("without") if self.past else self.app.versions[self.version].get("without")

    # -- facts -----------------------------------------------------------------------------------------------------
    def compared(self) -> list[Check]:
        """The checks made while the new version was serving. The rest teach what normal is, or check recovery."""
        return [c for c in self.checks if c.serving == RELEASE_VERSION]

    def before(self) -> list[Answer]:
        """What the old version answered in the checks before the release, while the guardian learned what is normal."""
        learning = [c for c in self.checks if c.decision is None and c.serving == STABLE_VERSION]
        return [a for c in learning for a in c.answers if a.role == STABLE_VERSION]

    def facts(self) -> list[Fact]:
        if self.past:
            return [
                Fact(f["key"], f["kind"], f["title"], tuple(f["lines"])) for f in self.past["facts"].values()
            ]
        return [*self._changes(), *self.read, *self._measured(), *self._logs(), *self._checks()]

    def changes(self) -> dict[str, Change]:
        """What this release changed, by the name that a sentence can point to."""
        return {f"c{i}": c for i, c in enumerate(self.app.changes(self.version, self.old), 1)}

    def _changes(self) -> Iterable[Fact]:
        for key, change in self.changes().items():
            yield Fact(key, "change", f"{change.file}: {change.text}", change.diff)

    def meets(self, later: bool = False) -> dict[str, set[str]]:
        """The kinds of test request that run through each change. With `later`, also those that find something that one
        of these left behind."""
        found = self.app.meets(self.version, self.old, later)
        return {key: found[change.file] for key, change in self.changes().items()}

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
        meets, changes = self.meets(), self.changes()
        for i, (route, sides) in enumerate(self.measured().items(), 1):
            met = [changes[key].file for key, routes in meets.items() if route in routes]
            way = (
                f"It runs through what changed in {listed(met)}"
                if met
                else "It runs through none of the changes"
            )
            yield Fact(
                f"m{i}",
                "measured",
                route,
                (*(f"{self.name(r)}: {summary(a)}" for r, a in sides.items()), way),
            )

    def _logs(self) -> Iterable[Fact]:
        """The same failure many times is one line, with how often it happened and what was asked for."""
        found = [(e.role, e.note, e.when) for e in self.early]
        failures: dict[tuple[str, str, str], list[str]] = {}
        asked: dict[tuple[str, str], set[str]] = {}
        failed: dict[tuple[str, str], set[str]] = {}
        for answer in (a for c in self.compared() for a in c.answers):
            asked.setdefault((answer.role, answer.route), set()).add(answer.path)
            if not answer.ok:
                failed.setdefault((answer.role, answer.route), set()).add(answer.path)
                failures.setdefault((answer.role, answer.route, answer.note), []).append(answer.path)
        for (role, route, note), paths in failures.items():
            some = ", ".join(sorted(Counter(paths), key=lambda p: (len(p), p))[:6])
            line = f"{times(len(paths))}, asking for {some}"
            if well := len(asked[role, route] - failed[role, route]):
                line += f", and never for the other {well} of that kind"
            found.append((role, note, line))
        for i, (role, note, line) in enumerate(found, 1):
            yield Fact(f"l{i}", "log", f"{self.name(role)}: {note}", (line, *self._about(role, note)))

    def _about(self, role: str, note: str) -> Iterable[str]:
        """What the code tells about an error of one of the two versions."""
        if NOT_THE_APP.match(note):
            yield "That did not come from the app itself: nothing answered in its place"
        if (at := PLACE.search(note)) and (text := self.code_at(role, at[1], int(at[2]))):
            new = role == RELEASE_VERSION and int(at[2]) in self.app.wrote(self.version, self.old, at[1])
            yield f"That line is {'new' if new else 'the same in both versions'}: {text}"
        if role == RELEASE_VERSION and (about := name_in(note)):
            for file in (c.file for c in self.changes().values() if touches(c, about)):
                yield f"“{about}” stands in what changed in {file}"

    def code_at(self, role: str, file: str, line: int) -> str:
        lines = self.app.files(self.name(role)).get(file, "").splitlines()
        return clean(lines[line - 1]) if 0 < line <= len(lines) else ""

    def _checks(self) -> Iterable[Fact]:
        for c in self.checks:
            if c.decision is None:
                continue
            lines = [f"{self.name(r)}: {summary([a for a in c.answers if a.role == r])}" for r in c.windows]
            for t in c.trouble:
                over = f"{t.route} on {self.name(c.serving)}, over its last {t.window.requests} requests"
                slow = f"95 of 100 took up to {t.window.p95_ms:.0f} ms, where {t.normal_ms:.0f} is normal"
                lines.append(f"{over}: {f'{t.window.errors} failed' if t.errors else slow}")
            word = {"breach": "bad", "healthy": "good", "no_data": "too few answers to judge"}[
                c.decision.verdict.status
            ]
            title = f"Check {c.index}: {self.name(c.serving)} was {word}"
            yield Fact(f"k{c.index}", "check", title, tuple(lines))

    # -- for the page ----------------------------------------------------------------------------------------------
    def shown(self) -> dict:
        q = self.question
        left = max(0, q.until - len(self.checks)) * self.every_s if q else 0
        return {
            "id": self.id,
            "version": self.version,
            "title": self.title,
            "without": self.without,
            "after": self.after,
            "from_version": self.old,
            "serving": self.name(self.serving),
            "phase": self.phase,
            "outcome": self.outcome,
            "blamed": self.blamed,
            "question": {"id": q.id, "left_s": left, "answered": q.keep is not None} if q else None,
            "suggestion": asdict(self.suggestion) if self.suggestion else None,
            "decided": [asdict(d) for d in self.decided],
            "started_at": self.started.isoformat(timespec="seconds"),
            "check_s": self.every_s,
            "windows": self.past["windows"] if self.past else [self._window(c) for c in self.checks],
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
            "trouble": [
                {
                    "route": t.route,
                    "requests": t.window.requests,
                    "errors": t.window.errors if t.errors else 0,
                    "p95_ms": round(t.window.p95_ms, 1),
                }
                for t in c.trouble
            ],
        }


def name_in(note: str) -> str | None:
    """The name that an error is about: something that is missing, or that is used in the wrong way."""
    found = ABOUT.match(note)
    return next((name for name in found.groups() if name), None) if found else None


def touches(change: Change, name: str) -> bool:
    """Whether a change took a name away, brought it in, or changed how it is defined."""
    word = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")
    gone, come = ([line for line in change.diff if line[0] == sign and word.search(line)] for sign in "-+")
    return bool(gone) != bool(come) or any(re.match(r"\+\s*(?:async )?(?:def|class) ", line) for line in come)


def listed(names: list[str]) -> str:
    """a, b and c"""
    return " and ".join(part for part in (", ".join(names[:-1]), names[-1]) if part)


def times(n: int) -> str:
    return {1: "once", 2: "twice"}.get(n, f"{n} times")


def summary(answers: list[Answer]) -> str:
    failed = sum(not a.ok for a in answers)
    middle = median([a.ms for a in answers]) if answers else 0
    return f"{failed} of {len(answers)} failed, usually answered in {middle:.0f} ms"

"""Keeps everything that was seen of a release, and brings it back as if it had just happened.

What the rules, the AI and the checks get to see is worked out from this again each time, by the code of today."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from statistics import median

from app.domain.guardian import Decision
from app.domain.policy import Verdict, Window, p95
from app.domain.routes import Trouble
from app.domain.state_machine import State
from app.online.record import Answer, Check, Decided, Early, Entry, Record
from cases import HERE, Case, all_cases, build

FOLDER = HERE / "recordings"


def path_of(key: str) -> Path:
    return FOLDER / f"{key}.json"


def pack(r: Record) -> dict:
    routes = [q["route"] for q in r.app.requests]
    checks = []
    for c in r.checks:
        d = c.decision
        checks.append(
            {
                "serving": c.serving,
                "visitor_got": c.visitor_got,
                "decision": d and [d.verdict.status, d.state_before, d.state_after, d.action],
                "reasons": list(d.verdict.reasons) if d else [],
                "trouble": [asdict(t) for t in c.trouble],
                # the version, the route, the address, whether it worked, how many ms it took, and what went wrong
                "answers": [
                    [a.role, routes.index(a.route), a.path, a.ok, round(a.ms, 3), a.note] for a in c.answers
                ],
            }
        )
    return {
        "every_s": r.every_s,
        "started": r.started.isoformat(timespec="seconds"),
        "outcome": r.outcome,
        "early": [asdict(e) for e in r.early],
        "thread": [asdict(e) for e in r.thread],
        "decided": [asdict(d) for d in r.decided],
        "checks": checks,
    }


def unpack(case: Case, kept: dict) -> Record:
    app = build(case)
    routes = [q["route"] for q in app.requests]
    r = Record(app, "1.1", "1.0", kept["every_s"], id=1)
    r.phase, r.outcome, r.started = "ended", kept["outcome"], datetime.fromisoformat(kept["started"])
    r.early = [Early(**e) for e in kept["early"]]
    r.thread = [Entry(**e) for e in kept["thread"]]
    r.decided = [Decided(**d) for d in kept["decided"]]
    r._said = 1 + max(e.seq for e in r.thread)
    for i, c in enumerate(kept["checks"]):
        answers = [
            Answer(role, routes[route], path, ok, ms, note)
            for role, route, path, ok, ms, note in c["answers"]
        ]
        windows = {role: _window(i, role, answers, r.every_s) for role in ("v1", "v2")}
        d = None
        if c["decision"]:
            status, before, after, action = c["decision"]
            d = Decision(
                windows[c["serving"]],
                Verdict(status, tuple(c["reasons"])),
                State(before),
                State(after),
                action,
            )
        trouble = tuple(
            Trouble(**t | {"window": Window(**t["window"]), "reasons": tuple(t["reasons"])})
            for t in c["trouble"]
        )
        r.checks.append(Check(i, windows, answers, c["serving"], c["visitor_got"], d, trouble))
    return r


def _window(index: int, role: str, answers: list[Answer], every_s: float) -> Window:
    mine = [a for a in answers if a.role == role]
    ms, t = [a.ms for a in mine], index * every_s
    errors = sum(not a.ok for a in mine)
    return Window(index, role, t, t + every_s, len(mine), errors, median(ms or [0.0]), p95(ms))


def save(case: Case, r: Record) -> None:
    FOLDER.mkdir(exist_ok=True)
    text = json.dumps(pack(r), ensure_ascii=False, indent=1)
    text = re.sub(r"\[\n\s+([^\[\]{}]*?)\n\s+\]", _in_one_line, text)
    path_of(case.key).write_text(text + "\n")


def _in_one_line(found: re.Match) -> str:
    """An answer is a short list, and there are hundreds of them."""
    return "[" + re.sub(r",\n\s+", ", ", found[1]) + "]"


def load(key: str) -> Record:
    return unpack(all_cases()[key], json.loads(path_of(key).read_text()))


def keys() -> list[str]:
    """The cases that have a recording."""
    return [key for key in all_cases() if path_of(key).exists()]

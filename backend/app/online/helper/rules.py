"""Fixed rules that say whether the release is to blame, and which of its changes is the suspect. No AI.

1. A route counts against the release only if the new version is clearly worse there than the old one was at the time.
2. If no route is worse, nothing in the release is blamed.
3. A changed file where the new version's own errors happened, written as (file, line 5) at their end, is the suspect,
   if the old version had no such errors. A file that an error only mentions does not count.
4. Otherwise it is the change that shares the most words with the worst route and the errors, if there is only one.
5. A version that never got as far as a visitor has no routes to compare. Rules 3 and 4 then go by its errors alone,
   without those that the old version had on the same request."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Literal

from ...domain.policy import p95
from ...domain.router import RELEASE_VERSION, STABLE_VERSION
from ..record import Answer, Fact, Record

Basis = Literal["direct", "indirect", "not_sure"]
COMMON = set(
    "get post new old error warning info the and for from with now not did was are has had http".split()
)
SLOWER, FLOOR_MS, MORE_ERRORS = 2.0, 100, 5.0  # twice as slow and 100 ms slower, or 5 points more errors


@dataclass(frozen=True)
class Finding:
    basis: Basis
    text: str
    suspect: str | None = None  # the name of a change, such as c1
    facts: tuple[str, ...] = ()
    blames: bool = False  # something is wrong with the release, also if it is not known which change did it


def worse_by(old: list[Answer], new: list[Answer]) -> float:
    """How much worse the new version is on one route. 0 means not clearly worse."""
    failed = [100 * sum(not a.ok for a in side) / len(side) if side else 0 for side in (old, new)]
    slow = [p95([a.ms for a in side]) for side in (old, new)]
    errors, slower = failed[1] - failed[0], slow[1] - slow[0]
    much_slower = slow[1] > SLOWER * slow[0] and slower >= FLOOR_MS
    return max(errors if errors >= MORE_ERRORS else 0, slower / 20 if much_slower else 0)


def words(text: str) -> set[str]:
    parts = re.findall(r"[a-z]+", text.replace("_", " ").lower())
    return {p.rstrip("s") for p in parts if len(p) > 2} - COMMON


def find(r: Record) -> Finding:
    finding = _find(r)
    return replace(finding, text=finding.text + _again(r)) if finding.blames else finding


def _again(r: Record) -> str:
    """What it tells that this release was made because another one went wrong."""
    before = r.after or {}
    if before.get("outcome") not in ("taken_back", "never_served"):
        return ""
    if before["version"] == r.version:
        return " It went wrong the last time too."
    return f" It went wrong without the change in {r.without['file']} too, so that change alone is not the trouble."


def _find(r: Record) -> Finding:
    facts = r.facts()
    logs = [f for f in facts if f.kind == "log"]
    own = [f for f in logs if f.title.startswith(f"{r.version}: ")]
    if r.outcome == "never_served":
        if not own:
            text = f"I cannot tell why {r.version} did not start. Nothing that it printed was recorded."
            return Finding("not_sure", text, facts=tuple(f.key for f in facts if f.kind == "change"))
        same = {f.lines for f in logs if f.title.startswith(f"{r.old}: ")}  # the request that failed
        if not (own := [f for f in own if f.lines not in same]):
            text = (
                f"I cannot blame release {r.version}: {r.old} failed the same test request at the same time."
            )
            return Finding("not_sure", text, facts=tuple(f.key for f in logs))
        clues = " ".join(f.title for f in own)
        return _suspect(r, facts, own, "it did not get as far as a visitor", clues, ())
    measured = {f.title: f for f in facts if f.kind == "measured"}
    worse = {
        route: worse_by(sides[STABLE_VERSION], sides[RELEASE_VERSION])
        for route, sides in r.measured().items()
    }
    worst = max(worse, key=worse.__getitem__, default=None)
    if worst is None or not worse[worst]:
        text = (
            f"I cannot blame release {r.version}: on the same requests it was not clearly worse than {r.old}."
        )
        return Finding("not_sure", text, facts=tuple(f.key for f in measured.values()))
    clues = f"{worst} {' '.join(f.title for f in own)}"
    return _suspect(r, facts, own, f"it is worse on {worst}", clues, (measured[worst].key,))


def _suspect(
    r: Record, facts: list[Fact], own: list[Fact], trouble: str, clues: str, shown: tuple[str, ...]
) -> Finding:
    """Which change of the new version fits its trouble? `own` are the errors of that version."""
    changes = [f for f in facts if f.kind == "change"]
    shown = (*shown, *(f.key for f in own[:2]))
    if named := _named_in_errors(changes, own):
        file, text = named.title.split(": ", 1)
        others = [
            f for f in facts if f.kind == "log" and f.title.startswith(f"{r.old}: ") and file in f.title
        ]
        if not others:
            said = f"The suspect is the change in {file}: “{text}”. The errors of {r.version} name that file, and {r.old} "
            said += (
                "has no such error."
                if r.outcome == "never_served"
                else "had no such errors on the same requests."
            )
            return Finding("direct", said, named.key, (named.key, *shown), blames=True)

    score = {f.key: len(words(f.title) & words(clues)) for f in changes}
    best = max(score.values(), default=0)
    leaders = [f for f in changes if score[f.key] == best]
    if best and len(leaders) == 1:
        file, text = leaders[0].title.split(": ", 1)
        said = (
            f"The suspect is the change in {file}: “{text}”. It fits what went wrong ({trouble}), but nothing recorded "
            "shows it directly."
        )
        return Finding("indirect", said, leaders[0].key, (leaders[0].key, *shown), blames=True)
    said = f"Something is wrong with {r.version}: {trouble}. I cannot tell which of its changes did it."
    return Finding("not_sure", said, facts=shown, blames=True)


def _named_in_errors(changes: list[Fact], own: list[Fact]) -> Fact | None:
    places = {m[1] for log in own if (m := re.search(r"\(([\w./-]+), line \d+\)$", log.title))}
    named = [c for c in changes if c.title.split(":", 1)[0] in places]
    return named[0] if len(named) == 1 else None

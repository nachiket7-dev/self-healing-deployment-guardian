"""Fixed rules that say whether the release is to blame, and which of its changes is the suspect. No AI.

1. A route counts against the release only if the new version is clearly worse there than the old one was at the time.
2. If no route is worse, nothing in the release is blamed.
3. The evidence is direct if the code itself proves it: the new version uses something that does not exist, or looks for
   something that nobody ever mentioned before, or it has no code any more for a request that found nothing. And without
   this one change that would not be so.
4. It is indirect if only this change touched the name that the errors are about, if it wrote the line where they
   happened, or if it is the only change that the requests that got worse run through. The code of the app tells that
   (../source.py). No words are compared, because an error can say what it likes. An error that says that something else
   did not answer is no evidence: it shows where the app asks, whoever is to blame.
5. A version that never got as far as a visitor has no routes to compare. Then the request that failed at its first try
   counts, unless the old version failed it too.

These rules also say whom the AI may still name after them. Direct evidence leaves it no choice. Otherwise it may name a
change that these requests run through, or one that leaves something behind that they use. It may say that nobody is to
blame where trouble outside of the release could look like this. And if both versions had the same trouble, a change is
only possible if it writes to the database, because that is the same one for both."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Literal

from ...domain.policy import p95
from ...domain.router import RELEASE_VERSION, STABLE_VERSION
from ..record import NO_CONNECTION, NOT_THE_APP, PLACE, Answer, Fact, Record, listed, name_in, touches
from ..remains import DATABASE

Basis = Literal["direct", "indirect", "not_sure"]
SLOWER, FLOOR_MS, MORE_ERRORS = 2.0, 100, 5.0  # twice as slow and 100 ms slower, or 5 points more errors
FIRST_TRY = "at the first try of "
NOBODY, NOT_SURE = "none", "not sure"  # what can be said instead of a change
# An error that says what the program looked for in vain.
LOOKED_FOR = re.compile(r"^(?:\d{3} )?(?:\w+\.)*(?:KeyError: |ModuleNotFoundError: No module named )'(\w+)")


@dataclass(frozen=True)
class Finding:
    basis: Basis
    text: str
    suspect: str | None = None  # the name of a change, such as c1
    facts: tuple[str, ...] = ()
    blames: bool = False  # something is wrong with the release, also if it is not known which change did it
    open: tuple[str, ...] = (NOBODY,)  # whom the AI may name: some of the changes, and nobody

    @property
    def blamed(self) -> str:
        """The verdict in one word."""
        return self.suspect or (NOT_SURE if self.blames else NOBODY)


def worse_by(old: list[Answer], new: list[Answer]) -> float:
    """How much worse the new version is on one route. 0 means not clearly worse."""
    failed = [100 * sum(not a.ok for a in side) / len(side) if side else 0 for side in (old, new)]
    slow = [p95([a.ms for a in side]) for side in (old, new)]
    errors, slower = failed[1] - failed[0], slow[1] - slow[0]
    much_slower = bool(old) and slow[1] > SLOWER * slow[0] and slower >= FLOOR_MS
    return max(errors if errors >= MORE_ERRORS else 0, slower / 20 if much_slower else 0)


def did_not_start(r: Record) -> bool:
    """Whether the new version never answered anything. If it did, each kind of request was tried on it once."""
    own = [e.when for e in r.early if e.role == RELEASE_VERSION]
    return r.outcome == "never_served" and not any(when.startswith(FIRST_TRY) for when in own)


def got_worse(r: Record) -> list[str]:
    """The kinds of test request that went wrong with the new version and not with the old one, the worst first. If it
    did not even start, that is all of them."""
    if r.outcome != "never_served":
        by = {
            route: worse_by(sides[STABLE_VERSION], sides[RELEASE_VERSION])
            for route, sides in r.measured().items()
        }
        return sorted((route for route in by if by[route]), key=lambda route: -by[route])
    failed = {role: {e.when for e in r.early if e.role == role} for role in (STABLE_VERSION, RELEASE_VERSION)}
    only_new = [when for when in failed[RELEASE_VERSION] if when not in failed[STABLE_VERSION]]
    return [q["route"] for q in r.app.requests if did_not_start(r) or f"{FIRST_TRY}{q['route']}" in only_new]


def old_got_worse(r: Record) -> bool:
    """Whether the old version had trouble too, compared with how it did before the release."""
    before = r.before()
    return any(
        worse_by([a for a in before if a.route == route], sides[STABLE_VERSION])
        for route, sides in r.measured().items()
    )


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
    logs, changes = [f for f in facts if f.kind == "log"], r.changes()
    own = [f for f in logs if f.title.startswith(f"{r.version}: ")]
    worse, served = got_worse(r), r.outcome != "never_served"
    if not served and not own:
        text = f"I cannot tell why {r.version} did not start. Nothing that it printed was recorded."
        return Finding("not_sure", text, facts=tuple(changes), blames=True, open=(*changes, NOBODY))
    if not worse:
        both = not served or old_got_worse(r)
        text = (
            f"I cannot blame release {r.version}: on the same requests it was not clearly worse than {r.old}."
        )
        if not served:
            text = (
                f"I cannot blame release {r.version}: {r.old} failed the same test request at the same time."
            )
        elif both:
            text = f"I cannot blame release {r.version}: {r.old} had the same trouble at the same time."
        shown = [f.key for f in facts if f.kind == "measured"] if served else [f.key for f in logs]
        return Finding("not_sure", text, facts=tuple(shown), open=(*(_shared(r) if both else ()), NOBODY))

    trouble = f"it is worse on {worse[0]}" if served else "it did not get as far as a visitor"
    same = {f.lines[0] for f in logs if f.title.startswith(f"{r.old}: ")}
    own = [f for f in own if f.lines[0] not in same] if not served else own
    shown = (
        *(f.key for f in facts if f.kind == "measured" and f.title == worse[0]),
        *(f.key for f in own[:2]),
    )
    if proven := _proven(r, worse):
        key, why = proven
        text = f"The suspect is the change in {changes[key].file}: “{changes[key].text}”. {why}"
        return Finding("direct", text, key, (key, *shown), blames=True, open=(key,))
    meets, reach = r.meets(), r.meets(later=True)
    able = [key for key in changes if meets[key] & set(worse) or did_not_start(r)]
    might = [key for key in changes if key in able or reach[key] & set(worse)]
    can_be = (*might, NOBODY) if _can_be_outside(r, worse, meets) else tuple(might)
    if pointed := _pointed_at(r, able, own, [f.title.split(": ", 1)[1] for f in logs if f not in own]):
        key, why = pointed
        text = f"The suspect is the change in {changes[key].file}: “{changes[key].text}”. {why}"
        return Finding("indirect", text, key, (key, *shown), blames=True, open=can_be)
    if len(able) == 1:
        c = changes[able[0]]
        only = f"It is the only change that {'these requests run' if served else 'the failed request runs'} through"
        if len(changes) == 1:
            only = "It is the only change"
        text = f"The suspect is the change in {c.file}: “{c.text}”. {only}, but nothing recorded shows directly that it did it."
        return Finding("indirect", text, able[0], (able[0], *shown), blames=True, open=can_be)
    if not might:
        text = f"I cannot blame release {r.version}: {trouble}, but such a request runs through none of its changes."
        return Finding("not_sure", text, facts=shown)
    files = listed([changes[key].file for key in able or might])
    text = f"Something is wrong with {r.version}: {trouble}. Such a request runs through what changed in {files}, and I cannot tell which of them did it."
    if not able:
        text = f"Something is wrong with {r.version}: {trouble}. Such a request runs through none of its changes, but it uses what requests through {files} leave behind. I cannot tell whether that did it."
    return Finding("not_sure", text, facts=shown, blames=True, open=can_be)


def _shared(r: Record) -> list[str]:
    """The changes that have to do with what is the same for both versions: the database."""
    sources, meets = [r.app.source(v) for v in (r.old, r.version)], r.meets()
    return [key for key in meets if any(DATABASE in s.leaves(route) for s in sources for route in meets[key])]


def _can_be_outside(r: Record, worse: list[str], meets: dict[str, set[str]]) -> bool:
    """Whether trouble outside of the release could look like this: nothing answered in place of the app, or something
    did not answer the app, or requests got worse that run through none of the changes, or all of them did, or the old
    version had trouble too."""
    notes = [e.note for e in r.early if e.role == RELEASE_VERSION]
    notes += [a.note for c in r.compared() for a in c.answers if a.role == RELEASE_VERSION and not a.ok]
    if any(
        note.startswith("no answer") or NOT_THE_APP.match(note) or NO_CONNECTION.search(note)
        for note in notes
    ):
        return True
    untouched = any(not any(route in met for met in meets.values()) for route in worse)
    return r.outcome != "never_served" and (
        untouched or len(worse) == len(r.app.requests) or old_got_worse(r)
    )


def _proven(r: Record, worse: list[str]) -> tuple[str, str] | None:
    """The one change without which the code would be whole, and what is wrong with it. Nothing has to run for that."""
    new, old = r.app.source(r.version), r.app.source(r.old)
    without = {key: r.app.source_without(r.version, r.old, c.file) for key, c in r.changes().items()}
    routes = [] if did_not_start(r) else worse
    names = {name for note in _notes(r, worse) if (name := name_in(note))}
    if lacks := [text for text in new.lacks(routes) if not names or names & set(re.findall(r"\w+", text))]:
        whole = [key for key, source in without.items() if not source.lacks(routes)]
        if len(whole) == 1:
            return whole[0], f"In {r.version} {lacks[0]}. Without this change nothing would be missing."
    for name in {m[1] for note in _notes(r, worse) if (m := LOOKED_FOR.match(note))} - old.mentions:
        whole = [key for key, source in without.items() if name not in source.mentions]
        if len(whole) == 1:
            return (
                whole[0],
                f"{r.version} looks for {name} and does not find it. Before this change nothing in the app asked for that.",
            )
    gone = [route for route in routes if old.takes(route) and not new.takes(route) and not new.unreadable]
    if gone and all(re.match(r"4\d\d\b", note) for note in _notes(r, gone)):
        whole = [key for key, source in without.items() if all(source.takes(route) for route in gone)]
        if len(whole) == 1:
            return (
                whole[0],
                f"{r.version} has no code any more that takes {gone[0]}, and that is what this change took away.",
            )
    return None


def _notes(r: Record, routes: list[str]) -> list[str]:
    """What the new version said when these requests failed, or what it printed when it did not start."""
    notes = [
        e.note for e in r.early if e.role == RELEASE_VERSION and e.when.removeprefix(FIRST_TRY) in routes
    ]
    notes += [e.note for e in r.early if e.role == RELEASE_VERSION and did_not_start(r)]
    seen = (a for c in r.compared() for a in c.answers if a.role == RELEASE_VERSION and not a.ok)
    return notes + [a.note for a in seen if a.route in routes]


def _pointed_at(r: Record, able: list[str], own: list[Fact], others: list[str]) -> tuple[str, str] | None:
    """The change that the errors of the new version point at, and why. `others` are the errors of the old one. The
    trouble can still come from another change, that gave this one something it did not expect."""
    changes = {key: c for key, c in r.changes().items() if key in able}
    for f in own:
        note = f.title.split(": ", 1)[1]
        if NO_CONNECTION.search(note):
            continue
        about, at = name_in(note), PLACE.search(note)
        if about and about not in map(name_in, others):
            touched = [key for key, c in changes.items() if touches(c, about)]
            if len(touched) == 1:
                return touched[0], f"{r.version} broke over “{about}”, and no other change touched that name."
        if at and at[1] not in [there[1] for other in others if (there := PLACE.search(other))]:
            for key, c in changes.items():
                if c.file == at[1] and int(at[2]) in r.app.wrote(r.version, r.old, c.file):
                    return (
                        key,
                        f"{r.version} broke in a line that this change wrote, and {r.old} has no such error.",
                    )
    return None

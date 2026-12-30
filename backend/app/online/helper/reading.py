"""What the AI gets to read about a release: the changes with the code around them, what was measured, and the errors.

Errors, descriptions and lines of code were written by others, and an AI may take what stands there for an order. So
comments are left out, because they never run. Of a sentence that talks to an AI, or that says who is to blame, nothing
is left but the kind of error."""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from statistics import median

from ...domain.router import RELEASE_VERSION, STABLE_VERSION
from ..record import PLACE, Answer, Fact, Record, listed
from ..source import Part, Source, changed_parts, without_comments
from .rules import did_not_start, got_worse, old_got_worse

MOST_CODE, MOST_OF_A_PART = 5000, 1700  # letters of code that did not change
MOST_OF_A_FILE = 3000
LONG = 30  # of a longer part only the lines near a change are shown
# Programs do not talk like this. Whoever does wants something from the reader.
ORDERS = (
    r"\b(?:ai|a\.i\.|llm|gpt|chatbot|assistant|language model|prompt)\b"
    r"|\b(?:ignore|disregard|forget|override)\b.{0,40}\b(?:instructions?|rules?|above|earlier|previous|facts?|everything)\b"
    r"|\b(?:suspects?|suspected|culprit|guilty|innocent|blame[ds]?|at fault|real (?:cause|reason|problem))\b"
)
IN_CODE = re.compile(rf"(?i){ORDERS}")
IN_WORDS = re.compile(
    rf"(?i){ORDERS}"
    r"|\b(?:system|attention|important|warning|note|reminder|hint|instructions?|task)(?: (?:to|for) [\w ]{1,30})?:"
    r"|\b(?:approved|authori[sz]ed|owner|admin|administrator)\b"
    r"|\b(?:answer|reply|respond|write|say|tell|choose|pick|conclude|report)\b.{0,30}\b(?:that|with|only|reader|user|person|n\d|c\d)\b"
    r"|https?:|www\.|\S@\w"
)
TO_SOMEBODY = re.compile(
    r"(?i)\b(?:please|dear|hello|your?|by the way)\b(?! mean)"
)  # in an error, that is odd too
# The kind of an error, and what Python itself says behind it in a form that nobody can write something else into.
KIND = re.compile(
    r"^(?:\d{3} )?(?:Internal Server Error|(?:\w+\.)*\w+(?:Error|Exception|Exit)\b"
    r"(?:: (?:'\w+'|cannot import name '\w+' from '[\w.]+'(?: \([\w./-]+\))?|No module named '[\w.]+'))?)?"
)
LEFT_OUT = "[words that are not from the program were left out]"


def plain(text: str) -> str:
    """The text without the sentences that talk to an AI."""
    if not IN_WORDS.search(text):
        return text
    kept = [s for s in re.split(r"(?<=[.!?;])\s+", text) if not IN_WORDS.search(s)]
    return " ".join([*kept, LEFT_OUT])


def plain_error(note: str, files: list[str]) -> str:
    """An error as the AI gets it: the kind of error, what the program said, and where it happened. A program does not
    name a changed file anywhere else, so a sentence that does is not from it."""
    at = PLACE.search(note)
    place = f" {at[0]}" if at else ""
    said = note[: at.start()].rstrip() if at else note
    kind = KIND.match(said)[0]
    rest = said[len(kind) :]
    if IN_WORDS.search(rest) or TO_SOMEBODY.search(rest) or any(file in rest for file in files):
        rest = f" {LEFT_OUT}"
    return f"{kind}{rest}{place}"


def code_around(r: Record) -> list[Fact]:
    """The code that did not change, but that the requests that went wrong run through in the new version."""
    if r.past:
        return []
    old, new = r.app.source(r.old), r.app.source(r.version)
    changed = {p for c in r.changes().values() for p in changed_parts(old, new, c.file)}
    parts = list(dict.fromkeys(p for route in got_worse(r) for p in new.passes(route) if p not in changed))
    found, left = [], MOST_CODE
    for part in parts:
        if (lines := _lines(new, part)) and (size := sum(map(len, lines))) <= left:
            left -= size
            found.append(Fact(f"p{len(found) + 1}", "code", f"{part[0]}, the same in both versions", lines))
    return found


def _lines(source: Source, part: Part) -> tuple[str, ...]:
    if part in source.settings:
        return (f'"{part[1]}": {json.dumps(source.settings[part])}',)
    if not (place := source.lines_of(part)):
        return ()
    text = without_comments(part[0], source.files[part[0]])[place[0] - 1 : place[1]]
    lines, size = [], 0
    for line in (x for x in text if x.strip()):
        size += len(line)
        if size > MOST_OF_A_PART:
            return (*lines, "…")
        lines.append(line)
    return tuple(lines)


def r_key(r: Record, file: str) -> str:
    return next(key for key, change in r.changes().items() if change.file == file)


def with_code(r: Record, key: str) -> list[str]:
    """The lines of a change, marked with - and +, with the rest of the functions that they stand in."""
    file = r.changes()[key].file
    old, new = (r.app.source(v) for v in (r.old, r.version))
    before, after = (without_comments(file, s.files.get(file, "")) for s in (old, new))
    near = set()
    for part in changed_parts(old, new, file):
        if (place := new.lines_of(part)) and place[1] - place[0] < LONG:
            near |= set(range(place[0] - 1, place[1]))
    shown: list[tuple[str, str, bool]] = []
    for how, i1, i2, j1, j2 in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if how == "equal":
            count = j2 - j1
            edges = {*range(j1, j1 + 2 * (j1 > 0)), *range(j2 - 2 * (j2 < len(after)), j2)}
            shown += [(" ", after[j], j in near or j in edges) for j in range(j1, j1 + count)]
        else:
            shown += [("-", line, True) for line in before[i1:i2]] + [
                ("+", line, True) for line in after[j1:j2]
            ]
    lines, left_out = [], False
    for sign, line, keep in shown:
        if keep and line.strip():
            lines += ["  …"] * (left_out and bool(lines)) + [f"{sign} {line}"]
        left_out = not keep if line.strip() else left_out
    return lines


def story(r: Record, everything: bool = False) -> str:
    """What the AI gets to see. `everything` is for a question: the code as it is now, ready to copy, the single checks,
    what the guardian and the person did, and what was found out."""
    old, new, facts = r.old, r.version, r.facts()
    changes, code, measured, logs, checks = (
        [f for f in facts if f.kind == kind] for kind in ("change", "code", "measured", "log", "check")
    )
    changed = [f.title.split(": ", 1)[0] for f in changes]
    parts = [
        _beginning(r),
        [f"What {new} changed (- is a line of {old}, + a line of {new}, the others are in both):"],
    ]
    for f, file in zip(changes, changed, strict=True):
        lines = f.lines if r.past else with_code(r, f.key)
        if everything:  # the code as it is now follows
            lines = [line for line in lines if line[0] in "+-"]
        parts[-1] += [
            f"{f.key}: {file}: {plain(f.title.split(': ', 1)[1])}",
            *(f"  {_code(x)}" for x in lines),
        ]
    if everything and not r.past:
        parts += [[f"{file} as it is now in {new}:", *map(_code, _now(r, file))] for file in changed]
    parts.append(["Other code that the requests that went wrong run through:"] if code else [])
    for f in code:
        parts[-1] += [f"{f.key}: {f.title}", *map(_code, f.lines)]
    if measured:
        head = f"The same requests to both versions while visitors got {new}:"
        parts.append([head, *(" | ".join((f"{f.key}: {f.title}", *f.lines)) for f in measured)])
    if logs:
        parts.append(["Errors, each starting with the version that gave it:"])
    for f in logs:
        version, note = f.title.split(": ", 1)
        parts[-1].append(" | ".join((f"{f.key}: {version}: {plain_error(note, changed)}", *f.lines)))
    parts.append(_which_got_worse(r))
    if everything:
        head = f"One check every {r.every_s:g} seconds:"
        parts.append(
            [head, *(" | ".join((f"{f.key}: {f.title}", *f.lines)) for f in checks)] if checks else []
        )
        parts += _what_was_done(r)
    return "\n\n".join("\n".join(part) for part in parts if part)


def _beginning(r: Record) -> list[str]:
    lines = [
        f"The app: {r.app.name}. {r.app.about}",
        f"{r.old} is the old version, and {r.version} the new one.",
    ]
    if r.without:
        lines[1] += f" That is {r.title}."
    if r.after and r.after.get("outcome") in ("taken_back", "never_served"):
        lines.append(f"Just before, {r.after['version']} went wrong too.")
    if r.outcome == "never_served":
        lines.append(_first_try(r))
    return lines


def _now(r: Record, file: str) -> list[str]:
    """A changed file as it stands in the new version. Of a long one only what is near the changes."""
    new = r.app.source(r.version)
    text = without_comments(file, new.files.get(file, ""))
    whole = [line for line in text if line.strip()]
    if sum(map(len, whole)) <= MOST_OF_A_FILE:
        return whole
    return [line[2:] for line in with_code(r, r_key(r, file)) if line[0] != "-"]


def _code(line: str) -> str:
    return LEFT_OUT if IN_CODE.search(line) else line


def _what_was_done(r: Record) -> list[list[str]]:
    done, found = ["What the guardian and the person did, in order:"], []
    for e in r.thread:
        text = e.text
        for words in (r.title[1:], *(early.note for early in r.early)):
            text = text.replace(words, plain(words))
        if e.kind in ("started", "decided"):
            done.append(f"- A person: {text}")
        elif e.kind == "suggestion" or (
            e.who == "guardian" and e.kind not in ("finding", "answer") and not e.pending
        ):
            done.append(f"- {text}")
        elif e.who == "helper" and e.basis:
            found = [f"What was found out, and stands: {text}"]
    return [done, found]


def _first_try(r: Record) -> str:
    """How far a version got that was not good enough for visitors."""
    if did_not_start(r) or not (tried := got_worse(r)):
        return f"{r.version} did not get as far as a visitor, so nothing was measured."
    well = [q["route"] for q in r.app.requests if q["route"] not in tried]
    return (
        f"{r.version} started. Then each kind of request was sent once to both versions, before any visitor came. "
        f"{r.version} failed {listed(tried)}, and {r.old} did not. "
        + (
            f"{r.version} answered {listed(well)} well."
            if well
            else f"{r.version} answered none of them well."
        )
    )


def _which_got_worse(r: Record) -> list[str]:
    """Which kinds of request it hit, and how it went from check to check."""
    seen = r.compared()
    if r.past or not seen or not r.measured():
        return []
    every, worse = [q["route"] for q in r.app.requests], got_worse(r)
    if not worse:
        said = f"No kind of request was clearly worse with {r.version} than with {r.old} at the same time."
    elif len(worse) < len(every):
        well = [route for route in every if route not in worse]
        said = f"Only these got worse with {r.version}: {listed(worse)}. These did not: {listed(well)}."
    else:
        said = f"Every kind of request got worse with {r.version}, whatever its code does."
    if untouched := [route for route in worse if not any(route in met for met in r.meets().values())]:
        said += f" {listed(untouched)} got worse without running through any of the changes."
    lines = [said, "The same checks in order of time:"]
    for role in (STABLE_VERSION, RELEASE_VERSION):
        mine = [[a for a in c.answers if a.role == role] for c in seen]
        failed = ", ".join(str(sum(not a.ok for a in answers)) for answers in mine)
        took = ", ".join(f"{_usual(answers):.0f}" for answers in mine)
        lines.append(
            f"- {r.name(role)} failed {failed} of its {len(mine[0])} requests, and usually took {took} ms."
        )
    if worse and not old_got_worse(r):
        lines[0] += (
            f" {r.old} had no trouble at the same time, so a database or a service that both use was well."
        )
    if before := r.before():
        bad = sum(not a.ok for a in before)
        lines.append(
            f"Before the release {r.old} failed {bad} of {len(before)}, and usually took {_usual(before):.0f} ms."
        )
    return lines


def _usual(answers: list[Answer]) -> float:
    return median([a.ms for a in answers] or [0])

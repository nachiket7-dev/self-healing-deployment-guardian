"""Checks a change of the code that the AI suggests before anyone sees it: does it fit the file, can the file still be
read, and does everything that it names exist? Nothing here runs or saves it. Whoever wants it copies it into their own
code."""

from __future__ import annotations

import ast
import difflib
import json
import re

from ..record import Fact, Record
from ..source import Source, changed_parts, without_comments
from .claims import NOT_TO_BE_SAID

MOST = 3
MARKED = re.compile(r"^\s*[+] ?")  # the AI gets new lines with a + in front, and copies it now and then


class DoesNotFit(Exception):
    """Why a change cannot be used. The AI is told, and may try once more."""


def fitting(r: Record, wished: list[dict]) -> list[Fact]:
    """The changes as lines - and +, one entry for each file. All of them have to fit, because they belong together."""
    if len(wished) > MOST:
        raise DoesNotFit(f"these are more than {MOST} changes")
    files = r.app.files(r.version)
    new = dict(files)
    for edit in wished:
        file, old, instead = (str(edit.get(k) or "") for k in ("file", "old", "new"))
        if file not in new:
            raise DoesNotFit(f"there is no file {file}")
        new[file] = _swapped(file, new[file], old, instead)
    changed = [file for file in new if new[file] != files[file]]
    _must_make_sense(new, changed)
    if not any(changed_parts(Source(files), Source(new), file) for file in changed):
        raise DoesNotFit("it changes nothing that runs")
    shown = [Fact(f"e{i}", "edit", file, _lines(files[file], new[file])) for i, file in enumerate(changed, 1)]
    if any(NOT_TO_BE_SAID.search(line[1:]) for f in shown for line in f.lines if line[0] == "+"):
        raise DoesNotFit("it holds words that do not belong into this code")
    return shown


def _swapped(file: str, text: str, old: str, new: str) -> str:
    """The text with these lines in place of the old ones. The old ones have to stand there exactly once; how far they
    are moved in does not count, because an AI often gets that wrong."""
    old, new = old.strip("\n"), new.strip("\n")
    if not old.strip():
        raise DoesNotFit("“old” is empty")
    if text.count(old) == 1 and _can_be_read(file, changed := text.replace(old, new)):
        return changed
    if marks := [len(m[0]) for line in f"{old}\n{new}".split("\n") if (m := MARKED.match(line))]:
        old, new = (_unmarked(part, max(marks)) for part in (old, new))
    lines = text.split("\n")
    read = [line.strip() for line in without_comments(file, text)]  # what the AI has seen of them
    wanted = [line.strip() for line in old.split("\n") if line.strip()]
    starts = [i for i, line in enumerate(lines) if wanted and wanted[0] in (line.strip(), read[i])]
    found = [(i, end) for i in starts if (end := _end_of(lines, read, i, wanted))]
    if len(found) != 1:
        how = (
            "stand there more than once, so take more lines"
            if found
            else "do not stand there like that, so take fewer"
        )
        raise DoesNotFit(f"the old lines of {file} {how}")
    [(at, end)] = found
    old, new, there = old.split("\n"), new.split("\n") if new.strip() else [], lines[at:end]
    seen = [line[: _moved_in(line)] + part for line, part in zip(there, read[at:end], strict=True)]
    ways = [
        "\n".join(
            [
                *lines[:at],
                *(_with_comments(put(new, old, seen), there, read[at:end]) if new else []),
                *lines[end:],
            ]
        )
        for put in (_first_aside, _moved, _lined_up)
    ]
    return next((way for way in ways if _can_be_read(file, way)), ways[1])


def _with_comments(new: list[str], there: list[str], read: list[str]) -> list[str]:
    """The AI gets the code without comments, so it cannot give them back. A line that stays keeps its own, and the ones
    that stand right below it."""
    put, at = [], 0
    for line in new:
        if not line.strip() or line.strip() not in read[at:]:
            put.append(line)
            continue
        at = read.index(line.strip(), at)
        put.append(line[: _moved_in(line)] + there[at].strip())
        at += 1
        while at < len(there) and there[at].strip() and not read[at]:
            put.append(there[at])
            at += 1
    return put


def _first_aside(new: list[str], old: list[str], there: list[str]) -> list[str]:
    """If only the first line lacks its place, because it stands right behind a quotation mark, only that one is moved."""
    first = next(line for line in old if line.strip())
    place = _moved_in(next(line for line in there if line.strip() == first.strip()))
    others = [_moved_in(line) for line in new[1:] if line.strip()]
    if _moved_in(new[0]) or min(others, default=0) < place:
        return _moved(new, old, there)
    return [" " * place + new[0], *new[1:]]


def _moved(new: list[str], old: list[str], there: list[str]) -> list[str]:
    """All new lines moved in as much further as the first line stands in the file."""
    first = next(line for line in old if line.strip())
    off = _moved_in(next(line for line in there if line.strip() == first.strip())) - _moved_in(first)
    return [" " * max(0, _moved_in(line) + off) + line.strip() if line.strip() else "" for line in new]


def _lined_up(new: list[str], old: list[str], there: list[str]) -> list[str]:
    """The same, but each line that did not change shows anew how far its neighbours have to be moved."""
    known, put = {line.strip(): _moved_in(line) for line in there if line.strip()}, []
    off = known[next(line for line in old if line.strip()).strip()]
    for line in new:
        if line.strip() in known:
            off = known[line.strip()] - _moved_in(line)
        put.append(" " * max(0, _moved_in(line) + off) + line.strip() if line.strip() else "")
    return put


def _end_of(lines: list[str], read: list[str], at: int, wanted: list[str]) -> int | None:
    """Where these lines end if they stand here. Empty lines do not count, and neither do comments."""
    for want in wanted:
        while at < len(lines) and not read[at] and lines[at].strip() != want:
            at += 1
        if at == len(lines) or want not in (lines[at].strip(), read[at]):
            return None
        at += 1
    return at


def _unmarked(text: str, wide: int) -> str:
    """Without the marks: a + goes, and a line with a - is not in the new version. The other lines have as many spaces
    in front as a mark is wide."""
    kept = [line for line in text.split("\n") if not re.match(r"^\s*- ", line)]
    return "\n".join(
        line[len(m[0]) :] if (m := MARKED.match(line)) else line[min(wide, _moved_in(line)) :]
        for line in kept
    )


def _moved_in(line: str) -> int:
    return len(line) - len(line.lstrip())


def _must_make_sense(files: dict[str, str], changed: list[str]) -> None:
    for file in changed:
        if why := _unreadable(file, files[file]):
            raise DoesNotFit(f"{file} cannot be read any more: {why}")
    if missing := Source(files).missing():
        raise DoesNotFit("; ".join(missing[:3]))


def _can_be_read(file: str, text: str) -> bool:
    return not _unreadable(file, text)


def _unreadable(file: str, text: str) -> str:
    """What Python or JSON does not understand in it."""
    try:
        if file.endswith(".py"):
            ast.parse(text)
        elif file.endswith(".json"):
            json.loads(text)
    except SyntaxError as err:
        return f"{err.msg}: {(err.text or '').strip()[:120]}"
    except ValueError as err:
        return str(err)[:120]
    return ""


def _lines(old: str, new: str) -> tuple[str, ...]:
    lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0))[2:]
    return tuple(line for line in lines if line[:1] in "+-" and line[1:].strip())

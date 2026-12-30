"""Tries the helper's advice on the code: what it wants changed is changed in a copy of the release, and that copy is
released like any other.

    backend/.venv/bin/python trials/helper/advice.py                # everything that has not been tried yet
    backend/.venv/bin/python trials/helper/advice.py trails-03      # only this one, once more

second/results/advice.json holds each change, old text and new text, and how the release with it ended. The helper writes
the new lines itself. Where it only says in words what to do, the smallest change that does it was made by hand. Advice
that names no change is not in it."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "backend")]

from cases import NEW, Case, Edit, base, build, edited  # noqa: E402
from rounds import SECOND  # noqa: E402
from world import release  # noqa: E402

TRIED = SECOND.results / "advice.json"
AT_ONCE = 6


def with_advice(case: Case, changes: dict[str, list]) -> Case:
    """The release with the advice followed: the same changes, and what the advice does to them or to other files. A file
    that is the old one again is no change any more."""
    more = {file: tuple((old, new) for old, new in swaps) for file, swaps in changes.items()}
    edits = [replace(e, swaps=e.swaps + more.pop(e.file, ())) for e in case.edits]
    edits += [Edit(file, "What the helper said", swaps) for file, swaps in more.items()]
    old = base(case.app)
    return replace(case, edits=tuple(e for e in edits if edited(old[e.file], e) != old[e.file]), outside=None)


def smallest(old: str, new: str) -> list[str]:
    """The lines that differ, with as many around them as it takes to find them again."""
    before, after = (text.splitlines(keepends=True) for text in (old, new))
    start, end = 0, 0
    while start < min(len(before), len(after)) and before[start] == after[start]:
        start += 1
    while end < min(len(before), len(after)) - start and before[-1 - end] == after[-1 - end]:
        end += 1
    while True:
        part = "".join(before[start : len(before) - end])
        if part and old.count(part) == 1:
            return [part, "".join(after[start : len(after) - end])]
        start, end = max(0, start - 1), max(0, end - 1)


def what_the_helper_wrote() -> dict[str, dict]:
    """The changes of its answers, for each release that somebody broke."""
    found = {}
    for line in (SECOND.results / "answers.jsonl").read_text().splitlines():
        row = json.loads(line)
        case = SECOND.cases[row["case"]]
        if row["way"] == "advice" and row["files"] and case.blame:
            now = build(case).files(NEW)
            changes = {file: [smallest(now[file], text)] for file, text in row["files"].items()}
            found[case.key] = {"by": "the helper", "changes": changes}
    return found


def in_its_own_process(key: str) -> str | None:
    done = subprocess.run([sys.executable, __file__, "--one", key], capture_output=True, text=True)
    if done.returncode:
        print(f"{key} could not be tried: {done.stderr.strip()[-600:]}")
    return done.stdout.strip() or None


def main() -> None:
    args, tried = sys.argv[1:], json.loads(TRIED.read_text()) if TRIED.exists() else {}
    if args[:1] == ["--one"]:
        case = with_advice(SECOND.cases[args[1]], tried[args[1]]["changes"])
        print(asyncio.run(release(case, seconds=1, watch=12)).outcome)
        return
    tried = what_the_helper_wrote() | tried
    TRIED.write_text(json.dumps(tried, ensure_ascii=False, indent=1) + "\n")
    todo = args or [key for key, advice in tried.items() if "ended" not in advice]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for key, ended in zip(todo, pool.map(in_its_own_process, todo), strict=True):
            if ended:
                tried[key]["ended"] = ended
                print(key, ended, sep="  ")
    tried = {key: tried[key] for key in SECOND.cases if key in tried}
    TRIED.write_text(json.dumps(tried, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()

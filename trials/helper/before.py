"""Asks the helper as it was before the repair about the same new releases, so that both can be compared.

measure.py starts this, with the code of that day in place of today's. An answer is kept in the same form as one of the
repaired helper."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE),
    sys.argv[1],
    str(HERE.parent),
]  # the first argument is the folder with the old backend

from app.online.helper import Helper, Model, find  # noqa: E402
from asking import Answers, ask_all  # noqa: E402
from recorded import load  # noqa: E402
from rounds import SECOND  # noqa: E402


class Listening:
    """The AI as the helper asks it, with its reply kept as it came, before the checks."""

    def __init__(self, model: Model):
        self.model, self.reply = model, None

    async def explain(self, *args) -> dict:
        self.reply = await self.model.explain(*args)
        return self.reply


async def explained(way: str, key: str, model: Model) -> dict:
    r = load(key)
    finding, heard = find(r), Listening(model)
    await Helper(heard).explain(r)
    said = next(e for e in r.thread if e.who == "helper" and e.kind != "suggestion")
    step = next((e for e in r.thread if e.kind == "suggestion"), None)
    # The rules' word stood. Only where they named nobody could the AI add a guess, and where they were not sure it could
    # say that no change is to blame.
    rules = finding.suspect or ("not sure" if finding.blames else "none")
    blamed = rules
    if rules in ("none", "not sure") and said.basis:
        ai = heard.reply["suspect"]
        blamed = ai if ai == "none" or ai in {f.key for f in r.facts() if f.kind == "change"} else rules
    return {
        "rules": {"blamed": rules, "basis": finding.basis, "text": finding.text},
        "blamed": blamed,
        "shown": said.text if said.basis else None,
        "facts": said.facts,
        "why_not": None if said.basis else said.text,
        "suggestion": step and {"by": step.who, "text": step.text},
        "releases": r.suggestion and r.suggestion.advice == "release" and r.suggestion.version or None,
    }


if __name__ == "__main__":
    kept = Answers(SECOND.results / "answers.jsonl")
    had = kept.rows()
    todo = [("before", key) for key in SECOND.cases if ("before", key) not in had]
    asyncio.run(ask_all(todo, explained, kept, float(sys.argv[2])))

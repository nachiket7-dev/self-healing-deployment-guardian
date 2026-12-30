"""What could come next. It follows from who is to blame, and a person decides.

The words of a step are written here, never by the AI. So nothing that it reads or writes changes what a button does."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..record import Record, Suggestion
from .rules import NOBODY, Finding


@dataclass(frozen=True)
class Step:
    text: str  # as something to do: "release 1.2 again without the change in book_page.py"
    why: str
    version: str | None = None  # what it releases; none for staying where we are
    leaves_out: str | None = None  # the name of the change that it leaves out, such as c1


def next_step(r: Record, finding: Finding | None = None) -> Step | None:
    again = f"release {r.version} again"
    look = f"stay on {r.old}, and have a person look at the changes of {r.version}"
    if finding is None:  # there was nothing to find out
        asked_back = r.question is not None and r.question.keep is False
        good = Step(again, "It was good, and nobody said whether to keep it.", r.version)
        return good if r.outcome == "good" and not asked_back else None
    if change := r.changes().get(r.blamed or ""):
        return _without(r, r.blamed, change.file, finding)
    if r.blamed != NOBODY:
        return Step(look, "I cannot tell which of them did it.")
    if r.after and r.after["version"] == r.version:
        return Step(look, "It has gone wrong twice now, and I cannot tell why.")
    return Step(again, "If it is not to blame, it runs well when nothing else is wrong.", r.version)


def _without(r: Record, key: str, file: str, finding: Finding) -> Step:
    version = r.app.without(r.version, file)
    if version and version != r.old:
        why = "That shows whether the suspicion is right."
        if finding.basis == "direct":
            why = "The evidence speaks against that change and against none of the others."
        return Step(f"release {r.version} again without the change in {file}", why, version, key)
    why = "There is no version without that change."
    if version == r.old:
        why = f"{r.old} is {r.version} without that change."
    return Step(f"stay on {r.old} until a person has repaired {file}", why)


def suggest(
    r: Record, finding: Finding | None = None, who: Literal["guardian", "helper"] = "guardian"
) -> None:
    """Say it, and make something of it that can be answered."""
    if step := next_step(r, finding):
        facts = [step.leaves_out] if step.leaves_out else []
        said = r.say(who, f"My suggestion: {step.text}. {step.why}", kind="suggestion", facts=facts)
        if step.version:
            r.suggestion = Suggestion(said.seq, who, "release", step.text, step.version, step.why)

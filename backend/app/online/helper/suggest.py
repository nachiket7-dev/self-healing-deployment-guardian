"""What could come next. Fixed rules say what is possible, the AI may choose from that, and a person decides.

The words of a step are written here, never by the AI. So nothing that it reads or writes changes what a button does."""

from __future__ import annotations

from dataclasses import dataclass

from ..record import Record, Suggestion
from .rules import Finding


@dataclass(frozen=True)
class Option:
    text: str  # as something to do: "release 1.2 again without the change in book_page.py"
    why: str  # the rules' own reason
    version: str | None = None  # what it releases; none for staying where we are
    leaves_out: str | None = None  # the name of the change that it leaves out, such as c1


def options(r: Record, finding: Finding | None = None) -> list[Option]:
    """What may be suggested now. The first one is what the rules would choose."""
    again = f"release {r.version} again"
    if finding is None:  # there was nothing to find out
        asked_back = r.question is not None and r.question.keep is False
        good = Option(again, "It was good, and nobody said whether to keep it.", r.version)
        return [good] if r.outcome == "good" and not asked_back else []
    look = f"stay on {r.old}, and have a person look at the changes of {r.version}"
    if not finding.blames:
        if r.after and r.after["version"] == r.version:
            return [Option(look, "It has gone wrong twice now, and I cannot tell why.")]
        why = "Nothing recorded shows that it is to blame, so it may have been only a moment."
        return [Option(again, why, r.version), Option(look, "")]
    files = {f.key: f.title.split(": ", 1)[0] for f in r.facts() if f.kind == "change"}
    if finding.suspect:
        file, why = files[finding.suspect], "That shows whether the suspicion is right."
        if finding.basis == "direct":
            why = "The errors name none of its other changes."
        why_not = "There is no version without that change."
        if r.app.without(r.version, file) == r.old:
            why_not = f"{r.old} is {r.version} without that change."
        repair = Option(f"stay on {r.old} until a person has repaired {file}", why_not)
        return [*_without(r, finding.suspect, file, why), repair]
    guesses = [o for key, file in files.items() for o in _without(r, key, file, "")]
    return [Option(look, "I cannot tell which of them did it."), *guesses]


def _without(r: Record, change: str, file: str, why: str) -> list[Option]:
    version = r.app.without(r.version, file)
    text = f"release {r.version} again without the change in {file}"
    return [Option(text, why, version, change)] if version and version != r.old else []


def suggest(r: Record, given: list[Option], chosen: Option | None = None, why: str = "") -> None:
    """Say it, and make something of it that can be answered. If the AI chose nothing, the rules speak for themselves.
    If it would rather stay, the step that the rules would take can still be chosen."""
    if not given:
        return
    option, who = (chosen, "helper") if chosen else (given[0], "guardian")
    why = why or option.why
    facts = [option.leaves_out] if option.leaves_out else []
    said = r.say(who, f"My suggestion: {option.text}. {why}".rstrip(), kind="suggestion", facts=facts)
    step = option if option.version else given[0]
    if step.version:
        advice = "release" if option.version else "stay"
        r.suggestion = Suggestion(said.seq, who, advice, step.text, step.version, why)

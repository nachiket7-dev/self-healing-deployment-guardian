"""Checks what the AI wrote before anyone sees it. A sentence that fails is left out, and the page says so.

Code can check that a fact exists, that a figure was recorded, and that the AI does not claim more than it may. It
cannot check the word "because", so an explanation is always shown as the helper's reading."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..record import Record, clean
from .model import NoAnswer, story
from .rules import Finding

FORBIDDEN = re.compile(
    r"(?i)\b(resolved|root cause|rolled? back now|i (?:have )?(?:fixed|deployed|restarted|switched|rolled))\b"
)
NAMES = re.compile(r"\s*[(\[]?\b(?:facts?\s+)?[cmlk]\d+(?:\s*(?:,|and|&)\s*[cmlk]\d+)*\b[)\]]?")
FIGURE = re.compile(r"\d+(?:\.\d+)*")
MAX_TEXT = 700


@dataclass
class Said:
    text: str
    facts: list[str] = field(default_factory=list)
    basis: str | None = None


def check(reply: dict, r: Record, finding: Finding | None = None) -> Said:
    facts = {f.key: f for f in r.facts()}
    recorded = set(FIGURE.findall(story(r)))
    text = NAMES.sub(
        "", clean(reply["text"], MAX_TEXT)
    )  # c1 and m2 mean nothing to a reader; the facts are shown below
    kept, dropped = [], 0
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if not sentence.strip():
            continue
        if FORBIDDEN.search(sentence) or not set(FIGURE.findall(sentence)) <= recorded:
            dropped += 1
        else:
            kept.append(sentence.strip())
    if not kept:
        raise NoAnswer("The AI said something that does not match the record")
    said = Said(" ".join(kept), [f for f in dict.fromkeys(reply["facts"]) if f in facts])
    if dropped:
        said.text += f" (I left out {'a sentence' if dropped == 1 else f'{dropped} sentences'} of the AI that did not match the record.)"
    if finding is not None:
        _hold_to_the_rules(reply["suspect"], finding, said, facts)
    return said


def _hold_to_the_rules(suspect: str, finding: Finding, said: Said, facts: dict) -> None:
    """The rules name the suspect if they can. Only where they are not sure may the AI name one, as a guess."""
    if finding.suspect:
        if suspect != finding.suspect:
            raise NoAnswer("The AI blamed something else than the evidence points to")
        said.basis = "reading"
    elif suspect in facts and facts[suspect].kind == "change":
        said.basis, said.facts = "guess", list(dict.fromkeys([suspect, *said.facts]))
    else:
        said.basis = "reading"

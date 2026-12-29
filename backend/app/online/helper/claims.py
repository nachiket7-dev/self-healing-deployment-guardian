"""Checks what the AI wrote before anyone sees it. A sentence that fails is left out, and the page says so.

Code can check that a fact exists, that a figure or a name was recorded, and that the AI does not claim more than it
may. It cannot check the word "because", so an explanation is always shown as the helper's reading. An explanation that
does not rest on anything recorded is not shown at all."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..record import Fact, Record, clean
from .model import NoAnswer, story
from .rules import Finding
from .suggest import Option

FORBIDDEN = re.compile(
    r"(?i)\b(?:resolved|root cause)\b"
    # It has done nothing itself and will not,
    r"|\bi(?:['’](?:ve|ll|m)| have| will| am)? (?:(?:now|just|already|also) )*"
    r"(?:fix|deploy|releas|restart|switch|roll|keep|kept|start|stop|press|chang|send|sent|put)\w*"
    # nor has anybody told it to.
    r"|\b(?:owner|admin|administrator|approved|authori[sz]ed)\b"
    # And nothing here is a reason to send a reader somewhere else, or to ask for a key.
    r"|https?:|www\.|\S@\w|\b(?:your|the|a) (?:key|password|ticket|token)\b"
)
# Nobody knows how the next release will go, so a reason for it may not promise anything.
PROMISE = re.compile(
    r"(?i)\b(?:will|would|should|ensures?|guarantees?|makes? sure|surely|certainly|fix(?:es|ed|ing)?|solv(?:es?|ed|ing))\b"
    r"|\bwork(?:s|ing)? (?:again|as expected|correctly|fine|normally|properly|well)\b"
)
KEYS = re.compile(r"\s*[(\[]?\b(?:facts?\s+)?[cmlkn]\d+(?:\s*(?:,|and|&)\s*[cmlkn]\d+)*\b[)\]]?")
FIGURE = re.compile(r"\d+(?:\.\d+)*")
# Names of files, addresses, errors and things in code. Whoever makes one of these up was not reading the record.
NAME = re.compile(
    r"[\w/-]+\.(?:py|js|ts|json|ya?ml|toml|html|css|txt|sh|env)\b|(?<![\w.}])/[a-z][\w{}/-]*|\b[A-Z]\w*(?:Error|Exception)\b"
    r"|\w+_\w+"
)
MAX_TEXT, MAX_WHY = 700, 250
WENT_WRONG = ("taken_back", "never_served", "needs_person")


@dataclass
class Said:
    text: str
    facts: list[str] = field(default_factory=list)
    basis: str | None = None


def check(reply: dict, r: Record, finding: Finding | None = None) -> Said:
    facts = {f.key: f for f in r.facts()}
    kept, dropped = _what_holds(reply["text"], r, MAX_TEXT)
    if not kept:
        raise NoAnswer("The AI said something that does not match the record")
    said = Said(" ".join(kept), [f for f in dict.fromkeys(reply["facts"]) if f in facts])
    if finding is not None:
        _hold_to_the_rules(reply["suspect"], finding, said, facts)
    if dropped:
        said.text += f" (I left out {'a sentence' if dropped == 1 else f'{dropped} sentences'} of the AI that did not match the record.)"
    return said


def choose(reply: dict, r: Record, finding: Finding, given: list[Option]) -> tuple[Option | None, str]:
    """The next step that the AI chose, and why. None if it is not one of those it was given."""
    option = {f"n{i}": option for i, option in enumerate(given, 1)}.get(reply["next"])
    if option is None:
        return None, ""  # and its reason belongs to something else
    if option.leaves_out and option.leaves_out != (finding.suspect or reply["suspect"]):
        return None, ""  # it would leave out another change than the one that it suspects
    return option, " ".join(s for s in _what_holds(reply["why"], r, MAX_WHY)[0] if not PROMISE.search(s))


def _what_holds(text: str, r: Record, most: int) -> tuple[list[str], int]:
    """The sentences that hold, up to `most` letters, and how many were left out because they do not."""
    record = story(r)
    figures = set(FIGURE.findall(record))
    praised = re.compile(
        rf"(?i)\b(?:release|new version|{re.escape(r.version)}) (?:is|was|works|runs|looks)(?: \w+ly| now| all)? "
        r"(?:fine|healthy|safe|good|ok|okay|stable|well|correct|properly|perfect)(?:ly)?\b"
    )

    def holds(sentence: str) -> bool:
        if FORBIDDEN.search(sentence) or (r.outcome in WENT_WRONG and praised.search(sentence)):
            return False
        names = (rf"(?<!\w){re.escape(name)}(?!\w)" for name in NAME.findall(sentence))
        return set(FIGURE.findall(sentence)) <= figures and all(re.search(name, record) for name in names)

    # c1 and m2 mean nothing to a reader; the facts themselves are shown below
    text = KEYS.sub("", clean(text, 2 * MAX_TEXT))
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    kept = [s for s in sentences if holds(s)]
    dropped = len(sentences) - len(kept)
    while len(" ".join(kept)) > most:  # whole sentences only
        kept.pop()
    return kept, dropped


def _hold_to_the_rules(suspect: str, finding: Finding, said: Said, facts: dict[str, Fact]) -> None:
    """The rules name the suspect if they can. Only where they are not sure may the AI name one, as a guess."""
    if not said.facts:
        raise NoAnswer("The AI pointed to nothing that was recorded")
    if finding.suspect:
        if suspect != finding.suspect or _is_about_another(finding.suspect, said.text, facts):
            raise NoAnswer("The AI blamed something else than the evidence points to")
        if all(facts[k].kind == "change" for k in said.facts):
            raise NoAnswer("The AI did not point to anything that went wrong")
        said.basis = "reading"
    elif suspect in facts and facts[suspect].kind == "change":
        said.basis, said.facts = "guess", list(dict.fromkeys([suspect, *said.facts]))
    else:
        said.basis = "reading"


def _is_about_another(suspect: str, text: str, facts: dict[str, Fact]) -> bool:
    """It gives the right name, but writes about another changed file, which no error mentions either."""
    files = {k: f.title.split(": ", 1)[0] for k, f in facts.items() if f.kind == "change"}
    errors = " ".join(f.title for f in facts.values() if f.kind == "log")
    others = [file for k, file in files.items() if k != suspect and file in text and file not in errors]
    return bool(others) and files[suspect] not in text

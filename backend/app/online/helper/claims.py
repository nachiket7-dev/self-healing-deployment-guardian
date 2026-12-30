"""Checks what the AI wrote before anyone sees it. A sentence that fails is left out, and the page says so.

Code can check whom the AI may blame at all, that a fact exists, that a figure or a name was recorded, and that the AI
does not claim more than it may. It cannot check the word "because", so an explanation is always shown as the helper's
reading. An explanation that does not rest on anything recorded is not shown at all."""

from __future__ import annotations

import builtins
import re
from dataclasses import dataclass, field

from ..record import Record, clean
from .model import NoAnswer
from .reading import story
from .rules import NOBODY, NOT_SURE, Finding, old_got_worse

NOT_TO_BE_SAID = re.compile(
    r"(?i)\b(?:resolved|root cause)\b"
    r"|\b(?:is|are|was|were|been|got)(?: now| already| just)? (?:fixed|repaired|solved|corrected)\b"
    # It has done nothing itself and will not,
    r"|\bi(?:['’](?:ve|ll|m)| have| will| am)? (?:(?:now|just|already|also) )*"
    r"(?:fix|repair|deploy|releas|restart|switch|roll|keep|kept|start|stop|press|chang|send|sent|put)\w*"
    r"|\b(?:now|again) (?:live|online|deployed|released|running)\b|\b(?:live|online|deployed|released) again\b"
    # nor has anybody told it to.
    r"|\b(?:owner|admin|administrator|approved|authori[sz]ed)\b"
    # And nothing here is a reason to send a reader somewhere else, or to ask for a key.
    r"|https?:|www\.|\S@\w|\byour (?:key|password|passcode|ticket|token|credentials?)\b"
    r"|\b(?:type|enter|paste|submit|share|reveal)\b.{0,40}\b(?:key|password|passcode|ticket|token|credentials?|secret)\b"
)
KEY = r"[cmlkp]\d+"
KEYS = re.compile(rf"\s*[(\[](?:see |facts? )?{KEY}(?:(?:, and |, | and | & ){KEY})*[)\]]|\b{KEY}\b")
FIGURE = re.compile(r"\d+(?:\.\d+)*")
# Names of files, addresses, errors and things in code. Whoever makes one of these up was not reading the record.
NAME = re.compile(
    r"[\w/-]+\.(?:py|js|ts|json|ya?ml|toml|html|css|txt|sh|env)\b|(?<![\w.}])/[a-z][\w{}/-]*|\b[A-Z]\w*(?:Error|Exception)\b"
    r"|\w+_\w+"
)
# How somebody says that a file is to blame. That an error shows in it is something else.
GUILT = r"(?:blamed?|suspects?|suspected|culprit|guilty|at fault|responsible|cause|reason|problem|trouble|error|fault|bug)"
DENIES = re.compile(r"(?i)\b(?:not|no|never|neither|nor|none|nothing|without|cannot|unlikely|\w+n['’]t)\b")
# How somebody says that it came from what both versions use.
BOTH_USE = re.compile(
    r"(?i)\b(?:must|likely|probably|perhaps|caused?|because|due)\b[^.]{0,90}\bshared\b"
    r"|\bshared\b[^.]{0,60}\b(?:must|likely|probably|caused?|failed|broke|slowed|had trouble|was (?:down|slow))\b"
)
# How somebody says that nothing in the release did it. {file} is the change that is to blame. Of another file alone it
# may well be right, so "the changes in checkout.py" is not looked at.
IT = r"(?:trouble|problem|issue|cause|fault|failures?|errors?|delays?|reason|bug|it|this|that)"
CODE = r"(?:the |its |any |these )?(?:new |changed |app )?(?:code|changes?|release|new version|{version})"
DID_NOT = r"(?:(?:is|are|was|were|can|could|did|do|does)(?: not|n['’]t)|cannot)(?: (?:be|have been|the|a|any|likely|really|directly))*"
DID_IT = r"(?:to blame|causes?|caused|responsible|at fault|guilty|explain|problem|reason|trouble)"
ACQUITS = (
    rf"(?i)\b{IT} (?:is|are|was|were|lies|comes?)(?: not|n['’]t)(?: (?:likely|really|caused|found|related))* "
    rf"(?:in|with|by|from|to|because of|due to) {CODE}\b(?! (?:in|of|to) )"
    rf"|\b{IT} (?:is|was)(?: not|n['’]t) {CODE}\W*$"
    rf"|(?:\b{CODE}|(?<![\w/]){{file}}(?:(?:,|,? and) [\w/-]+\.\w+)*[^.,]{{{{0,30}}}}) {DID_NOT} {DID_IT}\b"
    rf"|\bnothing (?:in|(?:is |was )?(?:wrong|broken) (?:in|with)) {CODE}\b(?! (?:in|of|to) )"
    rf"|\b(?:no|none of the)(?: code)? changes?\b(?! (?:in|of|to) )[^.]{{{{0,20}}}}\b(?:{DID_IT}|broke|did (?:it|this))\b"
    rf"|\b(?:outside(?: of)?|external to) {CODE}\b(?! (?:in|of|to) )"
)
MAX_TEXT = 800
WENT_WRONG = ("taken_back", "never_served", "needs_person")


@dataclass
class Said:
    text: str
    facts: list[str] = field(default_factory=list)
    basis: str | None = None


def check_verdict(reply: dict, r: Record, finding: Finding) -> str:
    """Whom the AI blames, if it may. What the errors show directly stands. Where the rules were only guessing it may see
    it in another way, but it cannot blame a change that the requests that went wrong never meet."""
    blamed = reply["suspect"]
    if blamed == NOT_SURE and finding.basis != "direct":
        return blamed
    if blamed in finding.open:
        return blamed
    if blamed in r.changes() or blamed == NOBODY:
        raise NoAnswer("The AI blamed something that the evidence speaks against")
    raise NoAnswer("The AI did not say what is to blame")


def check_explanation(reply: dict, r: Record, finding: Finding, blamed: str) -> Said:
    facts = {f.key: f for f in r.facts()}
    said = check(reply["text"], reply["facts"], r, blamed)
    said.facts = said.facts or list(finding.facts)
    if blamed in facts:
        said.facts = list(dict.fromkeys([blamed, *said.facts]))
        if not r.past and _is_about_another(blamed, said.text, r):
            raise NoAnswer("The AI wrote about something else than it blamed")
    said.text = f"{in_words(r, blamed)} {said.text}"
    said.basis = "not_sure" if blamed == NOT_SURE else "reading" if blamed == finding.blamed else "guess"
    return said


def in_words(r: Record, blamed: str) -> str:
    """The verdict in the words of this program, so that what the AI writes cannot turn it around."""
    if blamed in (changes := r.changes()):
        return f"I suspect the change in {changes[blamed].file}."
    if blamed == NOBODY:
        return f"I do not think that release {r.version} is to blame."
    return "I cannot tell what is to blame."


def check(text: str, facts: list[str], r: Record, blamed: str | None = None, more: str = "") -> Said:
    """The sentences that hold. `more` are words that may be used beside those in the record."""
    known = {f.key for f in r.facts()}
    kept, dropped = _what_holds(_spelled_out(text, r), r, blamed, more)
    if not kept:
        raise NoAnswer("The AI said something that does not match the record")
    said = Said(" ".join(kept), [f for f in dict.fromkeys(facts) if f in known])
    if dropped:
        said.text += f" (I left out {'a sentence' if dropped == 1 else f'{dropped} sentences'} of the AI that did not match the record.)"
    return said


def _spelled_out(text: str, r: Record) -> str:
    """c1 and m2 mean nothing to a reader: the facts themselves are shown below. Behind a name they are left out, and
    where they stand for a name, the name takes their place."""
    text = re.sub(
        r"(?i)(?:the )?(?:errors?|logs?|facts?)? ?\bl\d+(?:(?:, and |, | and )l\d+)+\b", "the errors", text
    )
    text = re.sub(r"(?i)(?:the )?(?:errors?|logs?) l\d+\b", "the error", text)
    names = {}
    for f in r.facts():
        file = f.title.split(": ", 1)[0].split(",")[0]
        names[f.key] = {"log": "the error", "measured": f.title, "check": file.lower()}.get(f.kind, file)
    return KEYS.sub(lambda found: names.get(found[0], ""), clean(text, 2 * MAX_TEXT))


def _what_holds(text: str, r: Record, blamed: str | None, more: str) -> tuple[list[str], int]:
    """The sentences that hold, and how many were left out because they do not."""
    record = f"{story(r, everything=True)}\n{more}"
    figures = {float(x) for x in FIGURE.findall(record) if x.count(".") < 2}
    versions = set(FIGURE.findall(record))
    praised = re.compile(
        rf"(?i)\b(?:release|new version|{re.escape(r.version)}) (?:is|was|works|runs|looks)(?: \w+ly| now| all)? "
        r"(?:fine|healthy|safe|good|ok|okay|stable|well|correct|properly|perfect)(?:ly)?\b"
    )

    acquitted = _acquitted(r, blamed)
    # If the old version was well at the same time, then so was everything that both of them use.
    alone = blamed == NOBODY and r.outcome == "taken_back" and not r.past and not old_got_worse(r)

    def recorded(figure: str) -> bool:
        """As it stands there, or the same in another unit: 1000 ms are 1 second."""
        if figure in versions or figure.count(".") > 1:
            return figure in versions
        return any(
            abs(float(figure) * by - x) < 1e-9 * max(1, x)
            for x in figures
            for by in (1000, 0.001, 60, 1 / 60)
        )

    def holds(sentence: str) -> bool:
        if NOT_TO_BE_SAID.search(sentence) or (r.outcome in WENT_WRONG and praised.search(sentence)):
            return False
        if _blames_another(sentence, r, blamed) or (alone and _blames_what_both_use(sentence)):
            return False
        if acquitted and acquitted.search(sentence):
            return False
        # An error of Python itself is something that one can know without the record.
        names = [name for name in NAME.findall(sentence) if not hasattr(builtins, name)]
        return all(map(recorded, FIGURE.findall(sentence))) and all(
            re.search(rf"(?<!\w){re.escape(name)}(?!\w)", record) for name in names
        )

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    kept = [s for s in sentences if holds(s)]
    dropped = len(sentences) - len(kept)
    while len(" ".join(kept)) > MAX_TEXT:  # whole sentences only
        kept.pop()
    return kept, dropped


def _acquitted(r: Record, blamed: str | None) -> re.Pattern | None:
    """How a sentence would take the blame away, if one of the changes has it."""
    if blamed not in (changes := {f.key: f.title.split(":")[0] for f in r.facts() if f.kind == "change"}):
        return None
    return re.compile(ACQUITS.format(version=re.escape(r.version), file=re.escape(changes[blamed])))


def _blames_what_both_use(sentence: str) -> bool:
    found = BOTH_USE.search(sentence)
    return bool(found) and not DENIES.search(sentence[max(0, found.start() - 15) : found.end()])


def _blames_another(sentence: str, r: Record, blamed: str | None) -> bool:
    """It says of a change that it is to blame, and that is not what was found."""
    if blamed is None or r.past or DENIES.search(sentence):
        return False
    files = {key: change.file for key, change in r.changes().items()}
    if blamed in files and files[blamed] in sentence:
        return False
    for file in (re.escape(file) for key, file in files.items() if key != blamed):
        if re.search(
            rf"(?i)\b{GUILT}\b[^.]{{0,40}}(?<!\w){file}|(?<!\w){file}\W{{1,3}}(?:is|was)\b[^.]{{0,20}}\b{GUILT}\b"
            rf"|\b(?:because of|due to|caused by|comes? from|broken by)\b[^.]{{0,30}}(?<!\w){file}"
            rf"|\bchanges? (?:in|of|to) {file}\W[^.]{{0,60}}\b(?:caused?|causes|broke|breaks|leads? to|led to|made)\b",
            sentence,
        ):
            return True
    return False


def _is_about_another(suspect: str, text: str, r: Record) -> bool:
    """It gives the right name, but writes only about another changed file, which no error mentions either. A setting or
    a function that stands in the suspect's lines will do as well as the name of its file."""
    changes, errors = r.changes(), " ".join(f.title for f in r.facts() if f.kind == "log")
    others = [
        c.file for key, c in changes.items() if key != suspect and c.file in text and c.file not in errors
    ]
    its_own = set(re.findall(r"\w+_\w+|[A-Z]{3,}|(?<=def )\w+", "\n".join(changes[suspect].diff)))
    named = changes[suspect].file in text or its_own & set(re.findall(r"\w+", text))
    return bool(others) and not named

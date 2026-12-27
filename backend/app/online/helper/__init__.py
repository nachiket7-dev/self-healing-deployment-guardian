"""Explains a release and answers questions about it. It can read the record and add words to the room, nothing else.

The fixed rules speak first and decide whether the release is to blame. The AI then explains, and code checks each of
its sentences before anyone sees it. This package may not import anything that deploys or switches; a test checks that."""

from __future__ import annotations

from ...domain.policy import ReleaseConfig
from ..record import Record
from .claims import check
from .model import Model, NoAnswer
from .rules import Finding, find


class Helper:
    def __init__(self, model: Model | None, steps: ReleaseConfig | None = None):
        self.model, self.steps = model, steps or ReleaseConfig()

    async def explain(self, r: Record) -> None:
        """The rules' finding at once, then the AI's reading of it."""
        if r.outcome == "needs_person":
            return  # both versions were unwell, and the guardian has said so
        finding = find(r)
        r.say("guardian", finding.text, kind="finding", facts=list(finding.facts), basis=finding.basis)
        note = r.say("helper", "Reading what was recorded.", pending=True)
        try:
            reply = await self._model().explain(r, finding, self.steps.helper_timeout_s)
            said = check(reply, r, finding)
            r.finish(note, said.text, facts=said.facts, basis=said.basis)
        except NoAnswer as err:
            text = f"{err}, so there is no explanation from me. What the rules found still stands."
            r.finish(note, text, kind="quiet")

    async def answer(self, r: Record, question: str) -> None:
        """A question from the person. While the release is going it is answered from the record, by code."""
        r.say("you", question, kind="question")
        if r.phase not in ("ended", "explaining"):
            r.say("guardian", so_far(r), kind="answer")
            return
        note = r.say("helper", "Looking in the record.", pending=True, kind="answer")
        try:
            said = check(await self._model().answer(r, question, self.steps.helper_timeout_s), r)
            r.finish(note, said.text, facts=said.facts)
        except NoAnswer as err:
            text = f"{err}, so I cannot answer this. Everything recorded is on this page."
            r.finish(note, text, kind="quiet")

    def _model(self) -> Model:
        if self.model is None:
            raise NoAnswer("The AI is not connected")
        return self.model


def so_far(r: Record) -> str:
    judged = [c for c in r.compared() if c.decision]
    bad = sum(c.decision.verdict.status == "breach" for c in judged)
    done = f"{r.version} has not been checked yet."
    if judged:
        done = f"So far {r.version} had {len(judged)} checks, {bad} of them bad."
    if r.question:
        done += " It is good so far, and I wait for your answer whether to keep it."
    return f"{done} Visitors are on {r.name(r.serving)}. Ask me why once the release is over."


__all__ = ["Finding", "Helper", "Model", "NoAnswer", "find"]

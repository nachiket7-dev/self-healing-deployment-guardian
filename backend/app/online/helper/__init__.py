"""Explains a release, suggests what could come next, and answers questions. It can read the record and write words,
nothing else.

The fixed rules speak first: they decide whether the release is to blame, and what may be suggested. The AI then
explains and chooses, and code checks each of its sentences before anyone sees it. This package may not import anything
that deploys or switches; a test checks that."""

from __future__ import annotations

from ...domain.policy import ReleaseConfig
from ..record import Record, Reply
from .claims import check, choose
from .model import Model, NoAnswer
from .rules import Finding, find
from .suggest import options, suggest


class Helper:
    def __init__(self, model: Model | None, steps: ReleaseConfig | None = None):
        self.model, self.steps = model, steps or ReleaseConfig()

    async def explain(self, r: Record) -> None:
        """The rules' finding at once, then the AI's reading of it, and last what could come next."""
        if r.outcome not in ("taken_back", "never_served"):
            # The guardian has said how it ended, and there is nothing to explain.
            return suggest(r, options(r))
        finding = find(r)
        r.say("guardian", finding.text, kind="finding", facts=list(finding.facts), basis=finding.basis)
        note = r.say("helper", "Reading what was recorded.", pending=True)
        given, chosen = options(r, finding), (None, "")
        try:
            reply = await self._model().explain(r, finding, given, self.steps.helper_timeout_s)
            said = check(reply, r, finding)
            r.finish(note, said.text, facts=said.facts, basis=said.basis)
            chosen = choose(reply, r, finding, given)
        except NoAnswer as err:
            text = f"{err}, so there is no explanation from me. What the rules found still stands."
            r.finish(note, text, kind="quiet")
        suggest(r, given, *chosen)

    async def answer(self, r: Record, question: str) -> Reply:
        """For the one who asked. While the release is going, code answers from the record."""
        if r.phase not in ("ended", "explaining"):
            return Reply("guardian", so_far(r))
        try:
            said = check(await self._model().answer(r, question, self.steps.helper_timeout_s), r)
            return Reply("helper", said.text, facts=said.facts)
        except NoAnswer as err:
            text = f"{err}, so I cannot answer this. Everything recorded is on this page."
            return Reply("helper", text, kind="quiet")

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
        done += " It is good so far, and I wait for an answer whether to keep it."
    return f"{done} Visitors are on {r.name(r.serving)}. Ask me why once the release is over."


__all__ = ["Finding", "Helper", "Model", "NoAnswer", "find"]

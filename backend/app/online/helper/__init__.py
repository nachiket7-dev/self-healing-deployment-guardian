"""Explains a release, suggests what could come next, and answers questions. It can read the record and write words,
nothing else.

The fixed rules speak first. Where they have direct evidence, that stands. Where they do not, the AI judges for itself,
but it can only blame a change that has to do with what went wrong. What is suggested follows from who is blamed. Code
checks each sentence of the AI before anyone sees it. This package may not import anything that deploys or switches; a
test checks that."""

from __future__ import annotations

import asyncio
import json

from ...domain.policy import ReleaseConfig
from ..record import Fact, Record, Reply
from .claims import check, check_explanation, check_verdict
from .edits import DoesNotFit, fitting
from .model import Model, NoAnswer
from .reading import code_around
from .rules import NOBODY, NOT_SURE, Finding, find
from .suggest import suggest

ONLY_WORDS = "I only explain. You decide with the buttons on this page."
NOT_ABOUT_IT = "That has nothing to do with this release, so nothing recorded here can answer it."


class Helper:
    def __init__(self, model: Model | None, steps: ReleaseConfig | None = None):
        self.model, self.steps = model, steps or ReleaseConfig()

    async def explain(self, r: Record) -> None:
        """The rules' finding at once, then the AI's reading of it, and last what could come next."""
        if r.outcome not in ("taken_back", "never_served"):
            return suggest(r)  # the guardian has said how it ended, and there is nothing to explain
        finding, who = find(r), "guardian"
        r.say("guardian", finding.text, kind="finding", facts=list(finding.facts), basis=finding.basis)
        note = r.say("helper", "Reading what was recorded.", pending=True)
        r.read, r.blamed = code_around(r), finding.blamed
        try:
            reply = await self._model().explain(r, finding, self.steps.helper_timeout_s)
            blamed = check_verdict(reply, r, finding)
            said = check_explanation(reply, r, finding, blamed)
            r.finish(note, said.text, facts=said.facts, basis=said.basis)
            if blamed != NOT_SURE:
                r.blamed, who = blamed, "helper"
        except NoAnswer as err:
            text = f"{err}, so there is no explanation from me. What the rules found still stands."
            r.finish(note, text, kind="quiet")
        suggest(r, finding, who)

    async def answer(self, r: Record, question: str) -> Reply:
        """For the one who asked. While the release is going, code answers from the record."""
        if r.phase not in ("ended", "explaining"):
            return Reply("guardian", so_far(r))
        try:
            async with asyncio.timeout(self.steps.helper_timeout_s):
                return await self._answer(r, question)
        except TimeoutError:
            why = f"The AI did not answer within {self.steps.helper_timeout_s:g} seconds"
        except NoAnswer as err:
            why = str(err)
        return Reply(
            "helper", f"{why}, so I cannot answer this. Everything recorded is on this page.", "quiet"
        )

    async def _answer(self, r: Record, question: str) -> Reply:
        limit, edits, why = self.steps.helper_timeout_s, [], ""
        reply = await self._model().answer(r, question, limit)
        if reply["asks"] in ("act", "other"):
            return Reply("helper", ONLY_WORDS if reply["asks"] == "act" else NOT_ABOUT_IT)
        if reply["asks"] == "code" and r.blamed != NOBODY and not r.past:
            edits, why = _fitting(r, reply)
            if why:  # it gets one more try, and knows why the first one was not good
                tried = f"You have wished for this change already: {json.dumps(reply['edits'], ensure_ascii=False)}\n"
                again = await self._model().answer(r, question, limit, f"{tried}It cannot be used: {why}.")
                better, still = _fitting(r, again)
                if better:
                    reply, edits, why = again, better, still
        written = "\n".join(line for f in edits for line in f.lines)
        said = check(reply["text"], reply["facts"], r, r.blamed, written)
        if reply["edits"] and not edits:
            said.text += " (I left out a change of the AI that does not fit the code.)"
        return Reply("helper", said.text, facts=said.facts, edits=edits)

    def _model(self) -> Model:
        if self.model is None:
            raise NoAnswer("The AI is not connected")
        return self.model


def _fitting(r: Record, reply: dict) -> tuple[list[Fact], str]:
    """The changes that the AI wished for, or why they cannot be used."""
    if not reply["edits"]:
        return [], "you gave no change of the code"
    try:
        return fitting(r, reply["edits"]), ""
    except DoesNotFit as err:
        return [], str(err)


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

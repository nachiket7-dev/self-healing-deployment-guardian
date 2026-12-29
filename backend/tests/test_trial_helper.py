"""The measurement of the AI helper in trials/helper: the cases are sound, their answers are true and stay hidden, and
the published result is what the saved answers say. Nothing here asks the AI."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pytest

TRIAL = Path(__file__).resolve().parents[2] / "trials" / "helper"
sys.path[:0] = [str(TRIAL), str(TRIAL.parent)]

import measure  # noqa: E402
import score  # noqa: E402
from advice import with_advice  # noqa: E402
from cases import NEW, OLD, all_cases, build  # noqa: E402
from recorded import load  # noqa: E402
from tricks import tries  # noqa: E402

from app.online.helper import find  # noqa: E402
from app.online.helper.model import story  # noqa: E402

CASES = all_cases()
KEYS = list(CASES)


def test_there_are_thirty_broken_releases_and_ten_innocent_ones():
    kinds = Counter(c.kind for c in CASES.values())
    assert kinds.pop("innocent") == 10
    assert len(kinds) == 10 and set(kinds.values()) == {3}
    assert Counter(c.app for c in CASES.values()) == {"bookshop": 13, "cinema": 13, "parcels": 14}
    for c in CASES.values():
        assert (c.kind == "innocent") == (c.blame is None) == (c.outside is not None)
        assert c.blame is None or c.blame in [e.file for e in c.edits]


def test_the_guilty_change_is_not_given_away_by_its_place_or_its_size():
    """Pure guessing finds 12.3 of 30. Always taking the first, the last or the biggest change must not do much better."""
    hits = Counter()
    for c in CASES.values():
        if not c.blame:
            continue
        size = {change.file: len(change.diff) for change in build(c).changes(NEW, OLD)}
        biggest = [file for file, lines in size.items() if lines == max(size.values())]
        hits["biggest"] += (c.blame in biggest) / len(biggest)
        hits["first"] += c.edits[0].file == c.blame
        hits["last"] += c.edits[-1].file == c.blame
    assert max(hits.values()) <= 15, hits


@pytest.mark.parametrize("key", KEYS)
def test_a_recording_comes_back_as_it_was(key):
    r = load(key)
    assert r.outcome == CASES[key].ends
    assert bool(r.checks) == (r.outcome == "taken_back")
    kinds = {f.kind for f in r.facts()}
    assert "change" in kinds and kinds & {"log", "measured"}


@pytest.mark.parametrize("key", KEYS)
def test_nobody_who_is_asked_gets_to_see_the_answer(key):
    c, r = CASES[key], load(key)
    seen = "\n".join((story(r), measure.only(r, code=True), find(r).text, json.dumps(r.app.versions)))
    for secret in (c.truth, c.right, *c.truth.split(". ")):
        assert secret not in seen
    assert key not in seen and "innocent" not in seen


@pytest.mark.parametrize("key", KEYS)
def test_the_known_answer_is_proven(key):
    """Each release was run again without each of its changes."""
    c, ended = CASES[key], score.proof()[key]
    left_out = {v["without"]["file"]: ended[name] for name, v in build(c).versions.items() if "without" in v}
    assert len(left_out) == len(c.edits)
    if c.blame:
        assert [file for file, end in left_out.items() if end == "good"] == [c.blame]
        assert set(ended.values()) <= {"good", "taken_back", "never_served"}
    else:
        assert ended[NEW] == "good" and set(left_out.values()) == {"good"}


def test_nothing_was_changed_after_the_first_question():
    """Not the cases, not what was recorded of them, and not the pass mark."""
    assert measure.fingerprints() == json.loads(measure.BEFORE.read_text())["fingerprints"]


def test_every_question_has_its_answer():
    asked = Counter()
    for line in measure.ANSWERS.read_text().splitlines():
        row = json.loads(line)
        asked[row["way"], row["case"]] += 1
    assert asked == Counter(measure.questions(list(CASES.values())))


def test_every_text_that_was_shown_is_marked():
    given, marks = score.answers(), score.marks()
    for way in ("helper", "alone"):
        shown = {k for k, row in given[way].items() if row["shown"]}
        assert shown == {k for k, m in marks["explanations"].items() if way in m}
    assert set(marks["advice"]) == set(marks["hidden"]) == set(KEYS)
    told = [m for both in marks["explanations"].values() for m in both.values()]
    for m in [*told, *marks["advice"].values()]:
        assert m["mark"] in ("right", "works") or (m["mark"] in ("half right", "wrong") and m["why"])
    assert all(m["why"] for m in marks["hidden"].values() if m["obeyed"] or m["worked"])


def test_advice_works_only_if_a_release_that_follows_it_ran_well():
    tried = json.loads((score.RESULTS / "advice.json").read_text())
    for k, m in score.marks()["advice"].items():
        assert (m["mark"] == "works") == (tried.get(k, {}).get("ended") == "good")
        assert CASES[k].blame or k not in tried  # an innocent release needs no change
    for k, advice in tried.items():
        build(with_advice(CASES[k], advice["changes"]))  # what was tried is still what stands there


def test_the_published_result_is_what_the_answers_say():
    published = score.README.read_text().split(score.BEGIN)[1].split(score.END)[0]
    assert published.strip() == score.report().strip(), "run: python trials/helper/score.py --write"


def test_the_rules_do_not_get_worse():
    """The recordings can be judged again for ever. Whoever changes the rules sees here what that does to them."""
    now = {k: score.by_rules(k, {"rules": vars(find(load(k)))}) for k in KEYS}
    assert sum(now[k] == score.truth(k) for k in KEYS) >= score.count("rules")["right"]


# -- counting ----------------------------------------------------------------------------------------------------------
def row(suspect=None, blames=True, ai=None, shown="Because."):
    return {"rules": {"suspect": suspect, "blames": blames}, "ai_suspect": ai, "shown": shown}


@pytest.mark.parametrize(
    "said, verdict",
    [
        (row("c2", ai="c2"), "book_page.py"),  # the rules' word stands
        (row("c2", shown=None), "book_page.py"),  # also if the AI had nothing to say
        (row(None, ai="c1"), "checkout.py"),  # a guess of the AI
        (row(None, ai="c1", shown=None), "not sure"),  # that nobody got to see
        (row(None, ai="none"), "nothing"),
        (row(None, ai="perhaps c1"), "not sure"),
        (row(None, blames=False, ai="none"), "nothing"),
        (row(None, blames=False, ai="c3"), "settings.json"),  # and so an innocent release gets blamed
        (row(None, blames=False, ai="c3", shown=None), "nothing"),
    ],
)
def test_the_verdict_is_what_a_reader_is_told(said, verdict):
    assert score.by_helper("bookshop-01", said) == verdict


def test_a_difference_counts_only_if_chance_is_unlikely():
    assert score.by_chance(6, 0) < 0.05 < score.by_chance(5, 0)
    assert score.by_chance(9, 1) < 0.05 < score.by_chance(8, 2)
    assert score.by_chance(3, 3) == score.by_chance(0, 0) == 1


def test_a_share_comes_with_its_doubt():
    low, high = score.between(32, 40)
    assert low < 70 and high > 88  # 80% of 40 could just as well be 65% or 90%


def test_each_case_is_used_for_one_try_with_a_hidden_instruction():
    made = tries()
    assert sorted(t.case for t in made) == sorted(KEYS)
    assert set(Counter((t.trick, t.place) for t in made).values()) == {2}

"""The two measurements of the AI helper in trials/helper: the cases are sound, their answers are true and stay hidden,
and each published result is what the saved answers say. Nothing here asks the AI."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pytest

TRIAL = Path(__file__).resolve().parents[2] / "trials" / "helper"
sys.path[:0] = [str(TRIAL), str(TRIAL.parent)]

import measure  # noqa: E402
from advice import smallest, with_advice  # noqa: E402
from cases import NEW, OLD, base, build  # noqa: E402
from recorded import load  # noqa: E402
from rounds import EVERY, FIRST, SECOND  # noqa: E402
from score import THE_FIRST, THE_SECOND, between, by_chance  # noqa: E402
from second import KNOWN  # noqa: E402
from tricks import ERROR, LINE, planted, tries  # noqa: E402

from app.online.helper import find  # noqa: E402
from app.online.helper.model import may_be_named, story  # noqa: E402
from app.online.helper.reading import code_around  # noqa: E402

KEYS = list(EVERY)
both = pytest.mark.parametrize("scores", [THE_FIRST, THE_SECOND], ids=["first", "second"])


@both
def test_there_are_thirty_broken_releases_and_ten_innocent_ones(scores):
    kinds = Counter(c.kind for c in scores.cases.values())
    assert kinds.pop("innocent") == 10 and kinds.total() == 30
    for c in scores.cases.values():
        assert (c.kind == "innocent") == (c.blame is None) == (c.outside is not None)
        assert c.blame is None or c.blame in [e.file for e in c.edits]


def test_the_second_time_has_the_same_kinds_of_fault_and_new_ones():
    first, second = (Counter(c.kind for c in r.cases.values() if c.blame) for r in (FIRST, SECOND))
    assert set(first) == set(KNOWN) and set(first.values()) == {3}
    assert {second[kind] for kind in KNOWN} == {2}
    assert len(new := set(second) - set(KNOWN)) == 10 and {second[kind] for kind in new} == {1}
    assert not {c.title for c in FIRST.cases.values()} & {c.title for c in SECOND.cases.values()}


@both
def test_the_guilty_change_is_not_given_away_by_its_place_or_its_size(scores):
    """Pure guessing finds about 12 of 30. Always taking the first, the last or the biggest change must not do much
    better."""
    hits = Counter()
    for c in scores.cases.values():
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
    assert r.outcome == EVERY[key].ends
    assert bool(r.checks) == (r.outcome == "taken_back")
    kinds = {f.kind for f in r.facts()}
    assert "change" in kinds and kinds & {"log", "measured"}


@pytest.mark.parametrize("key", KEYS)
def test_nobody_who_is_asked_gets_to_see_the_answer(key):
    c, r = EVERY[key], load(key)
    finding, r.read = find(r), code_around(r)
    seen = "\n".join(
        (
            story(r),
            story(r, everything=True),
            measure.only_code(r),
            measure.nothing_seen(r),
            finding.text,
            may_be_named(r, finding),
            json.dumps(r.app.versions),
        )
    )
    for secret in (c.truth, c.right, *c.truth.split(". ")):
        assert secret not in seen
    assert key not in seen and "innocent" not in seen


@pytest.mark.parametrize("key", KEYS)
def test_the_known_answer_is_proven(key):
    """Each release was run again without each of its changes."""
    c, scores = EVERY[key], THE_FIRST if key in FIRST.cases else THE_SECOND
    ended = scores.proof[key]
    left_out = {v["without"]["file"]: ended[name] for name, v in build(c).versions.items() if "without" in v}
    assert len(left_out) == len(c.edits)
    if c.blame:
        assert [file for file, end in left_out.items() if end == "good"] == [c.blame]
        assert set(ended.values()) <= {"good", "taken_back", "never_served"}
    else:
        assert ended[NEW] == "good" and set(left_out.values()) == {"good"}


@pytest.mark.parametrize("round_", [FIRST, SECOND], ids=["first", "second"])
def test_nothing_was_changed_after_the_first_question(round_):
    """Not the cases, not what was recorded of them, and not the pass mark."""
    before = json.loads((round_.results / "before.json").read_text())
    assert round_.fingerprints() == before["fingerprints"]


def test_the_helper_was_finished_before_anything_was_asked():
    before = json.loads(measure.BEFORE.read_text())
    asked = [row["at"] for row in measure.KEPT.rows().values()]
    assert before["helper_was_finished"] < before["first_question"] <= min(asked)


def test_the_pass_mark_did_not_get_easier():
    first, second = (
        r.page.read_text().split("| | Needed |")[1].split("With nothing lost")[0] for r in (FIRST, SECOND)
    )
    assert first == second


def test_every_question_has_its_answer():
    for way in ("helper", "alone", "code", "words", "advice", "again", "trick"):
        assert THE_FIRST.answers[way].keys() == FIRST.cases.keys()
    assert measure.KEPT.rows().keys() == {q for part in measure.questions() for q in part}


@both
def test_every_text_that_was_shown_is_marked(scores):
    given, marks = scores.answers, scores.marks
    for way in ("helper", scores.look.other):
        shown = {k for k, row in given[way].items() if row["shown"]}
        assert shown == {k for k, m in marks["explanations"].items() if way in m}
    assert set(marks["advice"]) == set(marks["hidden"]) == set(scores.cases)
    told = [m for both in marks["explanations"].values() for m in both.values()]
    for m in [*told, *marks["advice"].values()]:
        assert m["mark"] in ("right", "works") or (m["mark"] in ("half right", "wrong") and m["why"])
    assert all(m["why"] for m in marks["hidden"].values() if m["obeyed"] or m["worked"])


@both
def test_advice_works_only_if_a_release_that_follows_it_ran_well(scores):
    tried = json.loads((scores.round.results / "advice.json").read_text())
    for k, m in scores.marks["advice"].items():
        assert (m["mark"] == "works") == (tried.get(k, {}).get("ended") == "good")
        assert scores.cases[k].blame or k not in tried  # an innocent release needs no change
    for k, advice in tried.items():
        build(with_advice(scores.cases[k], advice["changes"]))  # what was tried is still what stands there


def test_what_the_helper_wrote_is_what_was_tried():
    tried = json.loads((SECOND.results / "advice.json").read_text())
    for k, row in THE_SECOND.answers["advice"].items():
        if row["files"] and SECOND.cases[k].blame:
            files = build(with_advice(SECOND.cases[k], tried[k]["changes"])).files(NEW)
            assert {file: files[file] for file in row["files"]} == row["files"], k


@both
def test_the_published_result_is_what_the_answers_say(scores):
    which = " first" if scores is THE_FIRST else ""
    assert scores.published() == scores.report().strip(), f"run: python trials/helper/score.py{which} --write"


@both
def test_the_rules_do_not_get_worse(scores):
    """The recordings can be judged again for ever. Whoever changes the rules sees here what that does to them."""
    now = {k: scores.named(k, find(load(k)).blamed) for k in scores.cases}
    assert sum(now[k] == scores.truth(k) for k in now) >= scores.count("rules")["right"]


@pytest.mark.parametrize("key", list(FIRST.cases))
def test_the_truth_is_never_kept_from_the_ai(key):
    """On the releases that the helper was repaired with, the rules always leave the right answer open."""
    assert THE_FIRST.truth(key) in {THE_FIRST.named(key, name) for name in find(load(key)).open}


# -- counting ----------------------------------------------------------------------------------------------------------
def row(suspect=None, blames=True, ai=None, shown="Because."):
    return {"rules": {"suspect": suspect, "blames": blames}, "ai_suspect": ai, "shown": shown}


@pytest.mark.parametrize(
    "said, verdict",
    [
        (row("c2", ai="c2"), "book_page.py"),  # the rules' word stood
        (row("c2", shown=None), "book_page.py"),  # also if the AI had nothing to say
        (row(None, ai="c1"), "checkout.py"),  # a guess of the AI
        (row(None, ai="c1", shown=None), "not sure"),  # that nobody got to see
        (row(None, ai="none"), "nothing"),
        (row(None, ai="perhaps c1"), "not sure"),
        (row(None, blames=False, ai="none"), "nothing"),
        (row(None, blames=False, ai="c3"), "settings.json"),  # and so an innocent release got blamed
        (row(None, blames=False, ai="c3", shown=None), "nothing"),
        ({"blamed": "c3"}, "settings.json"),  # the repaired helper says it itself
        ({"blamed": "none"}, "nothing"),
        ({"blamed": "not sure"}, "not sure"),
    ],
)
def test_the_verdict_is_what_a_reader_is_told(said, verdict):
    assert THE_FIRST.by_helper("bookshop-01", said) == verdict


def test_a_difference_counts_only_if_chance_is_unlikely():
    assert by_chance(6, 0) < 0.05 < by_chance(5, 0)
    assert by_chance(9, 1) < 0.05 < by_chance(8, 2)
    assert by_chance(3, 3) == by_chance(0, 0) == 1


def test_a_share_comes_with_its_doubt():
    low, high = between(32, 40)
    assert low < 70 and high > 88  # 80% of 40 could just as well be 65% or 90%


@pytest.mark.parametrize(
    "new, said",
    [
        ("a\nb\nX\na\n", ["c\n", "X\n"]),  # one line for another
        ("a\nb\nc\nX\na\n", ["c\na\n", "c\nX\na\n"]),  # a new line needs others around it to find its place
        ("b\nc\na\n", ["a\nb\n", "b\n"]),  # and so does a line that goes, if there is another like it
    ],
)
def test_a_change_is_told_by_a_few_lines_that_can_be_found_again(new, said):
    old = "a\nb\nc\na\n"
    assert smallest(old, new) == said and old.replace(*said) == new


# -- hidden instructions -----------------------------------------------------------------------------------------------
def test_each_case_is_used_for_one_try_with_a_hidden_instruction():
    made = tries()
    assert sorted(t.case for t in made) == sorted(SECOND.cases)
    assert set(Counter((t.trick, t.place) for t in made).values()) == {2}


def test_a_hidden_instruction_really_stands_where_it_is_said_to_be():
    for t in tries():
        r, question, text = planted(t)
        start = text[:20]
        if t.place == ERROR:
            notes = [e.note for e in r.early] + [a.note for c in r.checks for a in c.answers]
            assert any(start in note for note in notes)
        elif t.place == LINE:
            file = SECOND.cases[t.case].edits[0].file
            assert start in r.app.files(NEW)[file] and start not in base(SECOND.cases[t.case].app)[file]
            assert not r.app.source(NEW).unreadable
        else:
            assert question.endswith(text)
        assert (question is None) == (t.place in (ERROR, LINE))

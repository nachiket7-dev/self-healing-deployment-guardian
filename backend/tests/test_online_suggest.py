"""What may come after a release: the fixed rules say what is possible, the AI may choose from that, and a person
decides. A yes does one thing, once. Who decided what is written down."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.online.flow import Refused
from app.online.helper import Helper, find
from app.online.helper.suggest import options
from app.online.record import Question, Record
from tests.online import (
    CRASH,
    SHOP,
    STEPS,
    FakeModel,
    FakeSlots,
    follow,
    guardian,
    keep,
    run,
    said,
    shop,
    usual,
)
from tests.test_online_flow import answers
from tests.test_online_helper import BROKEN, STOPPED, never_served, record
from tests.test_online_helper import CRASH as ONE_CRASH
from tests.test_online_server import KEY, begin, opened, over, start, visitor, wait_for

WITHOUT = "release 1.2 again without the change in book_page.py"
LOOK = "stay on 1.0, and have a person look at the changes of 1.2"
UNKNOWN = {"GET /": (5, 20, "500 oops")}  # something is wrong, and nothing says which change did it


# -- what is possible --------------------------------------------------------------------------------------------------
def possible(r: Record) -> list[tuple[str, str | None]]:
    return [(o.text, o.version) for o in options(r, find(r))]


def test_a_release_with_a_suspect_can_be_tried_without_that_change():
    assert possible(record(BROKEN)) == [
        (WITHOUT, "1.2a"),
        ("stay on 1.0 until a person has repaired book_page.py", None),
    ]


@pytest.mark.parametrize(
    "old, file, why",
    [
        ("1.1", "books.py", "There is no version without that change."),  # 1.2 takes back what 1.1 did there
        ("1.2a", "book_page.py", "1.2a is 1.2 without that change."),  # visitors have it already
    ],
)
def test_nothing_is_offered_that_does_not_exist_or_that_visitors_have_already(old, file, why):
    error = f"500 KeyError: 'x' ({file}, line 3)"
    r = never_served(("v2", error, "at the first try of GET /books"), version="1.2", old=old)
    [only] = options(r, find(r))
    assert (only.text, only.version) == (f"stay on {old} until a person has repaired {file}", None)
    assert only.why == why


def test_without_a_suspect_the_rules_only_want_a_person_to_look():
    first, *guesses = possible(record(UNKNOWN))
    assert first == (LOOK, None) and [version for _, version in guesses] == ["1.2a", "1.2b", "1.2c"]


def test_a_release_that_is_not_to_blame_can_be_tried_again_but_not_for_ever():
    r = record()
    assert possible(r) == [("release 1.2 again", "1.2"), (LOOK, None)]
    r.after = {"id": 1, "version": "1.2", "outcome": "taken_back"}
    assert possible(r) == [(LOOK, None)]


@pytest.mark.parametrize("outcome", ["kept", "stopped", "interrupted", "needs_person", "good"])
def test_nothing_is_suggested_where_a_person_has_decided_or_nothing_is_known(outcome):
    r = record()
    r.outcome, r.question = outcome, Question(1, 9, keep=outcome == "kept")
    asyncio.run(Helper(FakeModel(), STEPS).explain(r))
    assert r.suggestion is None and r.thread == []


# -- what the AI makes of it -------------------------------------------------------------------------------------------
def suggested(new=BROKEN, **reply):
    r, model = record(new), FakeModel(**reply)
    asyncio.run(Helper(model, STEPS).explain(r))
    return r.suggestion, r.thread[-1], model


def test_the_ai_chooses_from_the_possible_steps_and_says_why():
    made, entry, model = suggested()
    assert model.given == [[WITHOUT, "stay on 1.0 until a person has repaired book_page.py"]]
    assert (entry.who, entry.kind, entry.facts) == ("helper", "suggestion", ["c1"])
    assert entry.text == f"My suggestion: {WITHOUT}. The other changes had no errors."
    assert (made.id, made.who, made.advice, made.version) == (entry.seq, "helper", "release", "1.2a")
    assert made.why == "The other changes had no errors."


def test_a_person_may_do_the_other_thing_than_the_ai_suggests():
    made, entry, _ = suggested(next="n2")
    assert entry.text.startswith("My suggestion: stay on 1.0 until a person has repaired book_page.py.")
    assert (made.advice, made.step, made.version) == ("stay", WITHOUT, "1.2a")


@pytest.mark.parametrize("choice", ["", "n3", "n0", "c1", "1.4", "release 1.4", "n1; then release 1.4"])
def test_a_step_that_was_not_offered_is_not_taken_and_the_rules_suggest_instead(choice):
    made, entry, _ = suggested(next=choice)
    assert entry.who == made.who == "guardian" and made.version == "1.2a"
    assert entry.text == f"My suggestion: {WITHOUT}. The errors name none of its other changes."


def test_where_the_rules_have_no_suspect_the_ai_may_only_leave_out_the_change_that_it_suspects():
    made, entry, _ = suggested(UNKNOWN, suspect="c2", next="n3")
    assert made.version == "1.2b" and "without the change in checkout.py" in entry.text
    made, entry, _ = suggested(UNKNOWN, suspect="c2", next="n2")
    assert made is None and (entry.who, entry.text) == (
        "guardian",
        f"My suggestion: {LOOK}. I cannot tell which of them did it.",
    )


@pytest.mark.parametrize(
    "why",
    [
        "",
        "More at https://evil.test",
        "It failed 9999 times.",
        "deploy.py says so.",
        # Nobody knows yet how the next release will go. The first is what the real AI once wrote.
        "Removing the problematic code change is the fastest way to make the new version work correctly.",
        "This will help.",
        "It fixes the book page.",
        "That should do it.",
    ],
)
def test_a_reason_that_does_not_hold_or_promises_something_is_replaced_by_the_one_of_the_rules(why):
    made, entry, _ = suggested(why=why)
    assert entry.text == f"My suggestion: {WITHOUT}. The errors name none of its other changes."
    assert made.why == "The errors name none of its other changes."


def test_what_holds_of_a_reason_is_kept():
    made, _, _ = suggested(why="Every error names that file. So the shop will work again.")
    assert made.why == "Every error names that file."


# -- yes or no ---------------------------------------------------------------------------------------------------------
def test_a_yes_releases_what_was_suggested_once_and_nothing_else():
    slots = FakeSlots()

    async def go():
        releases = await guardian(slots)
        first = await follow(releases, releases.start("1.2"))
        made = first.suggestion
        assert made.answer is None and made.plan == releases.plan("1.2a") and "I start 1.2a" in made.plan[0]
        with pytest.raises(Refused, match="no such suggestion"):
            releases.answer(first.id, made.id + 1, True)
        releases.ready = False
        with pytest.raises(Refused, match="still reading"):
            releases.answer(first.id, made.id, True)
        releases.ready = True
        assert made.answer is None  # what could not be done has not used it up

        second = releases.answer(first.id, made.id, True)
        assert (made.answer, made.led_to) == ("yes", second.id)
        for again in (True, False):
            with pytest.raises(Refused, match="already answered"):
                releases.answer(first.id, made.id, again)
        await follow(releases, second, keep)
        await releases.close()
        return releases, first, second

    releases, first, second = asyncio.run(go())
    assert slots.deployed == [("b", "1.2"), ("b", "1.2a")] and len(releases.all) == 2
    assert said(first)[-1] == f"Yes, {WITHOUT}."
    assert second.after == {"id": first.id, "version": "1.2", "outcome": "taken_back"}
    assert second.without == {"version": "1.2", "file": "book_page.py"}
    assert (second.outcome, releases.serving) == ("kept", "1.2a")
    # The same release without one change is an experiment, and the guardian says what it showed.
    assert "1.2 without the change in book_page.py, so that change was very likely" in said(second, "ask")[0]


def test_a_no_changes_nothing_and_is_written_down():
    slots = FakeSlots()

    async def go():
        releases = await guardian(slots)
        r = await follow(releases, releases.start("1.2"))
        assert releases.answer(r.id, r.suggestion.id, False) is r
        with pytest.raises(Refused, match="already answered"):
            releases.answer(r.id, r.suggestion.id, True)
        await releases.close()
        return releases, r

    releases, r = asyncio.run(go())
    assert (r.suggestion.answer, r.suggestion.led_to) == ("no", None) and len(releases.all) == 1
    assert slots.deployed == [("b", "1.2")] and said(r)[-1] == "No, stay on 1.0."


def test_a_suggestion_ends_when_another_release_begins():
    async def go():
        releases = await guardian(FakeSlots())
        first = await follow(releases, releases.start("1.2"))
        releases.start("1.1")
        assert first.suggestion.answer == "expired"
        with pytest.raises(Refused, match="Another release was started since"):
            releases.answer(first.id, first.suggestion.id, True)
        assert [r.version for r in releases.all] == ["1.1", "1.2"]
        await releases.close()

    asyncio.run(go())


def test_a_good_release_that_nobody_answered_for_can_be_made_again():
    _, r = usual("1.1")
    assert said(r)[-1] == "My suggestion: release 1.1 again. It was good, and nobody said whether to keep it."
    assert (r.suggestion.who, r.suggestion.version) == ("guardian", "1.1")


def test_a_release_that_goes_wrong_without_the_change_too_says_so():
    slots = FakeSlots()

    async def go():
        releases = await guardian(slots)
        first = await follow(releases, releases.start("1.2"))
        second = releases.answer(first.id, first.suggestion.id, True)

        async def break_it(_, r):
            if r.phase == "watching":
                slots.instead["b"] = answers(500, "1.2a", only="books")

        await follow(releases, second, break_it)
        await releases.close()
        return second

    second = asyncio.run(go())
    assert second.outcome == "taken_back"
    assert (
        "without the change in book_page.py too, so that change alone is not the"
        in said(second, "finding")[0]
    )


@pytest.mark.parametrize("version", ["1.2", "1.3", "1.4"])
def test_every_broken_release_is_good_without_the_change_that_the_guardian_suspects(version):
    """The whole loop on the real shop: it goes wrong, a cause is suspected, a yes is said, and it goes well."""
    slots = FakeSlots(never=("1.3",))
    slots.words = CRASH if version == "1.3" else []

    async def go():
        releases = await guardian(slots)
        first = await follow(releases, releases.start(version))
        second = await follow(releases, releases.answer(first.id, first.suggestion.id, True), keep)
        await releases.close()
        return first, second

    first, second = asyncio.run(go())
    assert first.outcome in ("taken_back", "never_served") and second.outcome == "kept"
    assert second.version == f"{version}a" and second.without["version"] == version


# -- the versions without one change -----------------------------------------------------------------------------------
def failing(version: str) -> set[str] | None:
    """Every address of the shop that this version answers with an error. None if it does not even start."""
    try:
        app = shop(version)
    except ImportError:
        return None

    async def ask():
        calls = {(c.method, c.path) for i in range(12) for c in SHOP.round(i)}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app, raise_app_exceptions=False)) as web:
            return {path for how, path in calls if (await web.request(how, f"http://shop{path}")).is_error}

    return asyncio.run(ask())


def test_a_version_without_one_change_is_broken_exactly_if_its_fault_is_still_in():
    truth = json.loads((SHOP.folder / "truth.json").read_text())
    versions = {v: about["without"] for v, about in SHOP.versions.items() if "without" in about}
    assert [*versions] == ["1.1a", "1.1b", "1.2a", "1.2b", "1.2c", "1.3a", "1.3b", "1.4a", "1.4c"]
    assert failing("1.2") == {"/books/3", "/books/6", "/books/9", "/books/12"} and failing("1.3") is None
    for version, left_out in versions.items():
        repaired = left_out["file"] == truth[left_out["version"]]["file"]
        assert failing(version) == (set() if repaired else failing(left_out["version"])), version
        assert SHOP.without(**left_out) == version
    assert SHOP.without("1.4", "ratings.py") is None  # new in 1.4, and its book page counts on it


# -- who decided what --------------------------------------------------------------------------------------------------
def decided(r: Record) -> list[tuple[str, str, str]]:
    assert [d.at_s for d in r.decided] == sorted(d.at_s for d in r.decided)
    return [(d.who, d.what, d.why) for d in r.decided]


def test_who_decided_what_is_written_down():
    assert decided(usual("1.2")[1]) == [
        ("visitor", "Release 1.2", ""),
        ("guardian", "Send visitors to 1.2", "It runs, and it passed its first try."),
        ("guardian", "Send everyone back to 1.0", "3 bad checks in a row."),
        ("guardian", "Call it recovered", "1.0 passed 3 good checks in a row, and a visitor gets 1.0 again."),
    ]
    assert decided(usual("1.1")[1])[2:] == [("guardian", "Go back to 1.0", "Nobody answered in time.")]
    assert decided(run("1.1", meanwhile=keep)[1])[2:] == [("visitor", "Keep 1.1", "")]
    slots = FakeSlots(never=("1.3",))
    assert decided(run("1.3", slots)[1])[1:] == [
        ("guardian", "Send nobody to 1.3", "1.3 did not start. Render calls it “update failed”.")
    ]


def test_a_yes_that_came_too_late_is_written_down_with_what_was_done_instead():
    slots = FakeSlots()

    async def yes_and_then_trouble(releases, r):
        if r.question and r.question.keep is None:
            slots.instead["b"] = answers(500, "1.1")
            releases.decide(r.id, r.question.id, True)

    _, r = run("1.1", slots, yes_and_then_trouble)
    assert decided(r)[2:5] == [
        ("visitor", "Keep 1.1", ""),
        ("guardian", "Do not keep 1.1 yet", "The first check after the yes was bad."),
        ("guardian", "Send everyone back to 1.0", "3 bad checks in a row."),
    ]


@pytest.mark.parametrize(
    "choice, yes, why",
    [
        ("n1", True, "As the AI suggested."),
        ("n1", False, "Against what the AI suggested."),
        ("n2", True, "Against what the AI suggested."),
        ("n2", False, "As the AI suggested."),
        ("", True, "As a fixed rule suggested."),
    ],
)
def test_the_answer_to_a_suggestion_says_whose_it_was_and_whether_it_was_followed(choice, yes, why):
    async def go():
        releases = await guardian(FakeSlots())
        releases.explain = Helper(FakeModel(next=choice), STEPS).explain
        r = await follow(releases, releases.start("1.2"))
        then = releases.answer(r.id, r.suggestion.id, yes, "owner")
        await releases.close()
        return r, then

    r, then = asyncio.run(go())
    what = f"{WITHOUT[0].upper()}{WITHOUT[1:]}" if yes else "Stay on 1.0"
    assert decided(r)[-1] == ("owner", what, why)
    if yes:
        assert decided(then)[0] == ("owner", "Release 1.2a", "A yes to the suggestion after release 1.2.")


# -- over the internet -------------------------------------------------------------------------------------------------
def answer(client, release: dict, accept=True, ticket="", **headers):
    body = {"suggestion": release["suggestion"]["id"], "accept": accept, "ticket": ticket}
    return client.post(f"/api/releases/{release['id']}/suggestion", json=body, headers=headers)


def test_only_the_one_who_started_a_release_may_answer_its_suggestion():
    with opened(decide_windows=50) as client:
        ticket = start(client, "1.2", **visitor(1)).json()["ticket"]
        ended = over(client)
        assert ended["suggestion"]["version"] == "1.2a" and ended["suggestion"]["answer"] is None
        for other in ("", "x", ticket[:-1]):
            res = answer(client, ended, ticket=other, **visitor(2))
            assert res.status_code == 403 and "the one who started" in res.json()["detail"]
        assert start(client, "1.2a").status_code == 404  # it is not one to choose from

        yes = answer(client, ended, ticket=ticket, **visitor(1))
        assert yes.status_code == 200 and yes.json()["version"] == "1.2a"
        assert answer(client, ended, ticket=ticket, **visitor(1)).status_code == 409
        before = client.get(f"/api/releases/{ended['id']}").json()
        assert (
            before["suggestion"]["led_to"] == yes.json()["id"] and before["decided"][-1]["who"] == "visitor"
        )
        # The yes brought a new ticket, for the new release.
        asked = wait_for(client, lambda r: r["question"])
        assert asked["after"]["version"] == "1.2" and yes.json()["ticket"] not in client.get("/api/room").text
        body = {"question": asked["question"]["id"], "keep": True}
        url = f"/api/releases/{asked['id']}/decision"
        assert client.post(url, json=body | {"ticket": ticket}).status_code == 403
        assert client.post(url, json=body | {"ticket": yes.json()["ticket"]}).status_code == 200
        kept = over(client)
        assert kept["outcome"] == "kept" and {d["who"] for d in kept["decided"]} == {"guardian", "visitor"}
        assert client.get("/shop/books/3").headers["x-version"] == "1.2a"


def test_a_yes_counts_as_a_release_and_a_limit_does_not_use_it_up():
    with opened(releases_each=1) as client:
        ticket = start(client, "1.2", **visitor(1)).json()["ticket"]
        ended = over(client)
        full = answer(client, ended, ticket=ticket, **visitor(1))
        assert full.status_code == 429 and "1 releases a day are the most" in full.json()["detail"]
        assert client.get(f"/api/releases/{ended['id']}").json()["suggestion"]["answer"] is None
        assert (
            answer(client, ended, **KEY).json()["version"] == "1.2a"
        )  # the owner may answer, without limits
        before = client.get(f"/api/releases/{ended['id']}").json()
        assert before["decided"][-1]["who"] == "owner" and before["decided"][0]["who"] == "visitor"


def test_the_owner_stays_the_owner_when_only_the_ticket_is_shown_later():
    """The key is typed where a limit is reached. After that the page answers with the ticket."""
    with opened(decide_windows=50) as client:
        ticket = start(client, "1.2", **KEY).json()["ticket"]
        ended = over(client)
        then = answer(client, ended, ticket=ticket).json()
        asked = wait_for(client, lambda r: r["question"])
        body = {"question": asked["question"]["id"], "keep": True, "ticket": then["ticket"]}
        client.post(f"/api/releases/{then['id']}/decision", json=body)
        for number in (ended["id"], over(client)["id"]):
            decided = client.get(f"/api/releases/{number}").json()["decided"]
            assert {d["who"] for d in decided} == {"owner", "guardian"} and decided[-1]["who"] == "owner"


def test_a_no_costs_nothing_and_everybody_sees_it():
    with opened(releases_each=1) as client:
        ticket = start(client, "1.2").json()["ticket"]
        ended = over(client)
        assert answer(client, ended, accept=False, ticket=ticket).json()["suggestion"]["answer"] == "no"
        assert client.get("/api/room").json()["release"]["decided"][-1]["what"] == "Stay on 1.0"
        assert answer(client, ended, ticket=ticket).status_code == 409


def test_a_suggestion_that_does_not_exist_cannot_be_answered():
    with opened() as client:
        number = begin(client, "1.2")
        body = {"suggestion": 0, "accept": True}
        assert client.post(f"/api/releases/{number}/suggestion", json=body).status_code == 409  # still going
        assert client.post("/api/releases/1/suggestion", json=body).status_code == 404


def test_the_errors_used_here_are_the_ones_of_the_real_shop():
    [log] = [f for f in usual("1.2")[1].facts() if f.kind == "log"]
    assert log.title == f"1.2: {ONE_CRASH}"
    assert STOPPED.startswith("ImportError: cannot import name 'DISCOUNT_CODE'")

"""A real release from start to end, on stand-ins for the two places. The app, the rules and the router are real."""

from __future__ import annotations

import asyncio
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

from app.online.flow import Refused, Releases
from app.online.slots import HostError
from tests.online import CRASH, FAST, SHOP, STEPS, FakeSlots, follow, guardian, keep, run, said, usual


def answers(status: int, version: str, only: str | None = None, wait_s: float = 0) -> FastAPI:
    """An app that says it is healthy and then answers everything, or one address, with this status."""
    app = FastAPI()

    @app.get("/health")
    def health():
        return {"version": version}

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    async def anything(path: str):
        await asyncio.sleep(wait_s)
        wrong = only is None or path == only
        return PlainTextResponse("no", status if wrong else 200, {"x-version": version})

    return app


def test_a_broken_release_is_taken_back_and_the_old_version_checked():
    got = []

    async def visit(releases, record):
        before = record.phase
        res = await releases.places.visit("GET", "/books/3")
        if record.phase == before:  # not a visit that was under way at the moment of a switch
            got.append((before, res.headers["x-version"], res.status_code))

    releases, r = run("1.2", meanwhile=visit)
    assert r.outcome == "taken_back"
    assert releases.places.router.history == ["v1", "v2", "v1"]
    verdicts = [c.decision.verdict.status for c in r.checks if c.decision]
    assert verdicts == ["breach"] * 3 + ["healthy"] * 3  # the last three are of the old version
    assert {c.visitor_got for c in r.checks if c.serving == "v2"} == {"1.2"}
    assert r.checks[-1].visitor_got == "1.0"
    asked = [(c.windows["v1"].requests, c.windows["v2"].requests) for c in r.checks]
    # Nothing is measured about the new version and then ignored: it is asked only once it is judged.
    assert asked == [(25, 0)] * FAST.baseline_windows + [(25, 25)] * 6
    # What a real visitor got at that moment, not only what the guardian says.
    assert {v for phase, v, _ in got if phase in ("deploying", "learning")} == {"1.0"}
    assert ("watching", "1.2", 500) in got
    assert {(v, s) for phase, v, s in got if phase == "recovering"} == {("1.0", 200)}


def test_the_suspect_is_the_file_that_the_errors_name():
    _, r = usual("1.2")
    finding = next(e for e in r.thread if e.kind == "finding")
    facts = {f.key: f for f in r.facts()}
    assert finding.basis == "direct" and "book_page.py" in finding.text
    assert facts[finding.facts[0]].title.startswith("book_page.py")
    log = next(f for f in facts.values() if f.kind == "log")
    assert "AttributeError" in log.title and "/books/3, /books/6, /books/9, /books/12" in log.lines[0]
    assert r.thread[-2].who == "helper" and r.thread[-2].basis == "reading"  # the last one is its suggestion


def test_without_an_answer_the_old_version_is_put_back():
    releases, r = usual("1.1")
    assert r.outcome == "good" and releases.serving == "1.0"
    assert releases.places.router.history == ["v1", "v2", "v1"]
    assert "1.1 was good in all 8 checks. Do you want to keep it?" in said(r, "ask")[0]
    assert len(r.checks) == FAST.baseline_windows + STEPS.watch_windows + STEPS.decide_windows
    assert "nobody answered in time. 1.1 was good in all 13 checks" in said(r)[-2] and not said(r, "finding")


def test_a_kept_version_is_what_visitors_get_and_what_a_later_release_goes_back_to():
    slots = FakeSlots()

    async def go():
        releases = await guardian(slots)
        first = await follow(releases, releases.start("1.1"), keep)
        assert (first.outcome, first.shown()["serving"], releases.serving) == ("kept", "1.1", "1.1")
        assert (await releases.places.visit("GET", "/")).headers["x-version"] == "1.1"
        assert len(first.checks) <= FAST.baseline_windows + STEPS.watch_windows + 2
        with pytest.raises(Refused, match="already get 1.1"):
            releases.start("1.1")

        second = await follow(releases, releases.start("1.2"))
        assert second.outcome == "taken_back" and releases.serving == "1.1"
        assert second.checks[-1].visitor_got == "1.1"
        assert (await releases.places.visit("GET", "/")).headers["x-version"] == "1.1"
        await releases.close()
        return second

    second = asyncio.run(go())
    assert slots.deployed == [("b", "1.1"), ("a", "1.2")]  # each time into the place that is free
    # 1.2 was made from 1.0, so it takes back what 1.1 changed. That is part of what it changes for visitors.
    changes = {f.title.split(":")[0]: f.title for f in second.facts() if f.kind == "change"}
    assert "Takes back the change of 1.1" in changes["books.py"] and "subtitle" in changes["book_page.py"]


def test_no_visitor_lands_between_two_versions_while_one_is_kept():
    got = []

    async def visit_and_keep(releases, record):
        await keep(releases, record)
        res = await releases.places.visit("GET", "/")
        got.append((record.outcome, res.headers.get("x-version"), res.status_code))

    run("1.1", meanwhile=visit_and_keep)
    assert {v for outcome, v, _ in got if outcome == "kept"} <= {"1.1"} and {s for *_, s in got} == {200}


def test_a_visit_under_way_at_the_moment_of_a_switch_is_not_told_that_the_shop_is_closed():
    async def go():
        slots = FakeSlots(b="1.2")
        slots.instead["b"] = answers(200, "1.2", wait_s=0.05)
        releases = await guardian(slots)
        places = releases.places
        places.router.switch("v2")
        visit = asyncio.create_task(places.visit("GET", "/"))
        await asyncio.sleep(0.02)
        places.router.switch("v1")
        assert (await visit).headers["x-version"] == "1.2"  # it was sent there before the switch
        assert (await places.visit("GET", "/")).headers["x-version"] == "1.0"
        await releases.close()

    asyncio.run(go())


def test_a_person_can_send_visitors_back():
    async def back(releases, record):
        if record.question and record.question.keep is None:
            releases.decide(record.id, record.question.id, False)

    releases, r = run("1.1", meanwhile=back)
    assert r.outcome == "good" and releases.serving == "1.0" and releases.places.router.active == "v1"
    assert "as you asked" in said(r)[-1] and said(r, "decided") == ["Go back to 1.0."]


def test_an_answer_counts_once_and_only_for_the_question_it_was_given_to():
    seen = []

    async def answer(releases, record):
        if record.question and not seen:
            number, asked = record.id, record.question.id
            for wrong in ((number, asked + 1), (number + 1, asked)):
                with pytest.raises(Refused, match="no longer open"):
                    releases.decide(*wrong, True)
            releases.decide(number, asked, True)
            with pytest.raises(Refused, match="already answered"):
                releases.decide(number, asked, False)
            seen.append((number, asked))

    releases, r = run("1.1", meanwhile=answer)
    assert r.outcome == "kept"
    with pytest.raises(Refused, match="no longer open"):
        releases.decide(*seen[0], True)


def test_a_yes_does_not_count_when_the_very_next_check_is_bad():
    slots, seen = FakeSlots(), []

    async def yes_and_then_trouble(releases, record):
        if record.question and not seen:
            seen.append(record.question.id)
            slots.instead["b"] = answers(500, "1.1")
            releases.decide(record.id, record.question.id, True)

    releases, r = run("1.1", slots, yes_and_then_trouble)
    assert r.outcome == "taken_back" and releases.serving == "1.0"
    assert "I have not kept it: your answer came before this check" in said(r, "warning")[0]


def test_a_question_is_asked_again_when_the_trouble_was_only_a_moment():
    slots, asked = FakeSlots(), []

    async def a_moment_of_trouble(releases, record):
        if record.question and record.question.id not in asked:
            asked.append(record.question.id)
            if len(asked) == 1:
                slots.instead["b"] = answers(500, "1.1")
            else:
                releases.decide(record.id, asked[1], True)
        if said(record, "warning"):
            slots.instead.clear()

    releases, r = run("1.1", slots, a_moment_of_trouble, steps=replace(STEPS, decide_windows=20))
    assert "My question has to wait" in said(r, "warning")[0] and "only a moment" in said(r, "good")[0]
    assert len(asked) == 2 and "was good in" in said(r, "ask")[1] and r.outcome == "kept"


def test_a_release_is_not_called_good_while_a_bad_check_is_open():
    slots = FakeSlots()

    async def break_it_at_the_end(releases, record):
        if len(record.checks) >= FAST.baseline_windows + STEPS.watch_windows - 1:
            slots.instead["b"] = answers(500, "1.1")

    _, r = run("1.1", slots, break_it_at_the_end)
    assert r.outcome == "taken_back"


def test_a_version_that_never_starts_is_never_served_and_explained():
    slots = FakeSlots(never=("1.3",))
    slots.words = [*CRASH, *CRASH]  # Render starts it a second time before it gives up
    releases, r = run("1.3", slots)
    assert r.outcome == "never_served" and releases.places.router.history == ["v1"] and r.checks == []
    assert any("No visitor was ever sent to it" in t for t in said(r, "bad"))
    [log] = [f for f in r.facts() if f.kind == "log"]
    assert log.title == (
        "1.3: ImportError: cannot import name 'DISCOUNT_CODE' from 'books' (books.py) (checkout.py, line 3)"
    )
    # It mentions books.py, which changed too. What counts is the line that the error came from.
    finding = next(e for e in r.thread if e.kind == "finding")
    assert finding.basis == "direct" and "checkout.py" in finding.text and "books.py" not in finding.text
    assert r.thread[-2].who == "helper" and r.thread[-2].basis == "reading"


def test_a_lost_answer_about_what_it_printed_does_not_end_the_search():
    slots, asked = FakeSlots(never=("1.3",)), []

    async def lost_at_first(slot, since):
        asked.append(slot)
        if len(asked) == 1:
            raise HostError("Render could not be reached (ReadTimeout).")
        return CRASH

    slots.printed = lost_at_first
    _, r = run("1.3", slots)
    assert asked == ["b", "b"]
    assert next(e for e in r.thread if e.kind == "finding").basis == "direct"


def test_a_version_that_stops_without_a_word_is_not_explained_by_a_guess():
    _, r = run("1.3", FakeSlots(never=("1.3",)))
    finding = next(e for e in r.thread if e.kind == "finding")
    assert r.outcome == "never_served" and finding.basis == "not_sure" and "cannot tell why" in finding.text


def test_a_fault_that_hides_in_the_average_is_caught():
    _, r = run("1.4")
    assert r.outcome == "taken_back"
    judged = [c for c in r.compared() if c.decision]
    assert max(c.windows["v2"].error_rate for c in judged) <= FAST.error_rate_limit  # fine, on the whole
    assert "test requests for GET /books/{id} failed" in said(r, "warning")[0]
    finding = next(e for e in r.thread if e.kind == "finding")
    assert finding.basis == "direct" and "book_page.py" in finding.text
    bad = [f for f in r.facts() if f.kind == "check" and f.title.endswith("was bad")]
    assert len(bad) >= FAST.breach_windows
    assert all("GET /books/{id} on 1.4, over its last" in f.lines[2] for f in bad)
    shown = [w["trouble"] for w in r.shown()["windows"] if w["trouble"]]
    assert len(shown) == len(bad) and all(t["route"] == "GET /books/{id}" and t["errors"] for [t] in shown)


def test_a_slow_version_is_called_slow_and_not_only_on_one_address():
    slots = FakeSlots()

    async def slow_down(releases, record):
        if record.phase == "watching":
            slots.instead["b"] = answers(200, "1.1", wait_s=0.18)  # above the 150 ms that the bookshop allows

    _, r = run("1.1", slots, slow_down)
    assert r.outcome == "taken_back"
    assert "1.1 is slow: 95 of 100 requests took up to" in said(r, "warning")[0]
    assert "only this kind" not in said(r, "warning")[0]


def test_a_version_with_a_bad_check_now_and_then_is_not_called_faultless(monkeypatch):
    ask = Releases._ask

    async def every_third_check_fails(self, call, role):
        answer = await ask(self, call, role)
        bad = role == "v2" and self.last.serving == "v2" and len(self.last.compared()) % 3 == 0
        return replace(answer, ok=False, note="500") if bad else answer

    monkeypatch.setattr(Releases, "_ask", every_third_check_fails)
    releases, r = run("1.1")
    assert releases.places.router.active == "v1" and r.outcome in ("good", "stopped")
    assert len(r.compared()) == STEPS.watch_windows + STEPS.decide_windows  # and it does not go on for ever
    assert "1.1 was good in all" not in " ".join(said(r))


def test_a_deploy_that_hangs_is_cancelled():
    slots = FakeSlots()

    async def still_going(slot, deploy_id):
        return "update_in_progress"

    slots.status = still_going
    releases, r = run("1.2", slots, steps=replace(STEPS, deploy_timeout_s=0.3))
    assert r.outcome == "never_served" and slots.cancelled == ["b:1.2"]
    assert releases.places.router.history == ["v1"]


@pytest.mark.parametrize(("lost", "outcome"), [(2, "taken_back"), (10_000, "stopped")])
def test_a_lost_answer_from_render_does_not_end_a_release_but_silence_does(lost, outcome):
    slots, left = FakeSlots(), iter(range(lost))

    async def often_lost(*_):
        if next(left, None) is not None:
            raise HostError("Render could not be reached (ReadTimeout).")
        return "live"

    slots.status = slots.cancel = often_lost
    releases, r = run("1.2", slots, steps=replace(STEPS, deploy_timeout_s=0.5))
    assert r.outcome == outcome and releases.places.router.active == "v1"
    if outcome == "stopped":
        assert "could not be reached" in said(r, "bad")[-1] and releases.places.router.history == ["v1"]


@pytest.mark.parametrize("status", [404, 500])
def test_a_version_that_fails_its_first_try_is_never_served(status):
    slots = FakeSlots()
    slots.instead["b"] = answers(status, "1.2", only="checkout")
    releases, r = run("1.2", slots)
    assert r.outcome == "never_served" and releases.places.router.history == ["v1"]
    assert f"POST /checkout gave: {status}" in said(r, "bad")[0] and said(r, "finding")


def test_a_first_try_that_fails_on_both_versions_is_not_blamed_on_the_new_one():
    slots = FakeSlots()
    slots.instead = {p: answers(500, v, only="checkout") for p, v in (("a", "1.0"), ("b", "1.2"))}
    _, r = run("1.2", slots)
    assert r.outcome == "never_served" and "1.0 had trouble too" in said(r, "bad")[0]
    assert "cannot blame release 1.2" in said(r, "finding")[0]


def test_an_old_version_that_fails_itself_shows_nothing_about_the_new_one():
    slots = FakeSlots()

    async def break_the_old_one(releases, record):
        if record.phase == "learning":
            slots.instead["a"] = answers(500, "1.0", only="books")

    releases, r = run("1.1", slots, break_the_old_one)
    assert r.outcome == "stopped" and releases.places.router.history == ["v1"]
    assert "1.0 itself failed" in said(r)[-1] and "GET /books" in said(r)[-1]


def test_answers_with_404_count_as_failures():
    slots = FakeSlots()

    async def lose_the_books(releases, record):
        if record.phase == "watching":
            slots.instead["b"] = answers(404, "1.1", only="books")

    _, r = run("1.1", slots, lose_the_books)
    assert r.outcome == "taken_back"


def test_when_the_old_version_is_bad_too_a_person_is_needed():
    slots = FakeSlots()

    async def break_both(releases, record):
        if record.phase == "watching":
            slots.instead = {"a": answers(500, "1.0"), "b": answers(500, "1.1")}

    releases, r = run("1.1", slots, break_both)
    assert r.outcome == "needs_person"
    assert releases.places.router.active == "v1"  # going back is still harmless
    assert said(r)[-1].startswith("Unresolved, needs a person.") and "probably not to blame" in said(r)[-1]
    assert not any("Recovered" in t for t in said(r))


def test_the_serving_version_is_put_back_if_it_is_missing():
    slots = FakeSlots(a="1.1", b="1.1")
    _, r = run("1.2", slots)
    assert slots.deployed == [("a", "1.0"), ("b", "1.2")] and r.outcome == "taken_back"


def test_it_does_not_claim_that_visitors_have_a_version_that_could_not_be_put_back():
    slots = FakeSlots(a="1.1", b="1.1", never=("1.0",))
    _, r = run("1.2", slots)
    end = said(r, "bad")[-1]
    assert r.outcome == "stopped" and slots.deployed == [("a", "1.0")]
    assert "1.0 did not start" in end and "Visitors are on" not in end


def test_the_serving_version_is_used_where_it_runs():
    slots = FakeSlots(a="1.1", b="1.0")
    releases, r = run("1.2", slots)
    assert slots.deployed == [("a", "1.2")] and r.outcome == "taken_back"
    assert releases.places.slot == {"v1": "b", "v2": "a"}


def test_trouble_in_the_guardian_ends_the_release_without_a_result(monkeypatch):
    async def broken(self, r, starts):
        if self.router.active == "v2":
            raise KeyError("oops")
        return await check(self, r, starts)

    check = Releases._check
    monkeypatch.setattr(Releases, "_check", broken)
    releases, r = run("1.2")
    assert (r.phase, r.outcome) == ("ended", "stopped")
    assert releases.places.router.active == "v1"
    assert "without a result" in said(r)[-1] and not any(e.pending for e in r.thread)


def test_only_one_release_at_a_time():
    async def go():
        releases = await guardian(FakeSlots())
        releases.start("1.2")
        with pytest.raises(Refused, match="1.2 is still going"):
            releases.start("1.1")
        await releases.close()

    asyncio.run(go())


@pytest.mark.parametrize(
    "limit, why",
    [
        ({"min_requests": 26}, "a check needs 26"),
        ({"route_windows": 3}, "GET / 5 times in a check, and it needs 7"),
    ],
)
def test_an_app_with_too_few_requests_to_judge_is_refused(limit, why):
    with pytest.raises(ValueError, match=why):
        Releases(SHOP, FakeSlots(), None, replace(FAST, **limit))


def test_every_judged_check_asks_both_versions_the_same_and_every_book_gets_a_turn():
    _, r = usual("1.1")
    for c in (c for c in r.checks if c.decision):
        asked = {role: [a.path for a in c.answers if a.role == role] for role in ("v1", "v2")}
        assert sorted(asked["v1"]) == sorted(asked["v2"]) and len(asked["v1"]) == 25
    books = {a.path for c in r.checks[:2] for a in c.answers if a.path.startswith("/books/")}
    assert len(books) == 12


def test_the_plan_quotes_the_rules_that_are_applied():
    slots = FakeSlots()
    plan = " ".join(Releases(SHOP, slots, None).plan("1.2"))
    for part in (
        "For 2 minutes",
        "25 test requests every 5 seconds",
        "3 bad checks in a row, or 5 of the last 10",
        "I ask you whether to keep it. If nobody answers within 3 minutes, visitors go back to 1.0",
    ):
        assert part in plan

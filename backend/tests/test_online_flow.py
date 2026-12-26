"""A real release from start to end, on stand-ins for the two places. The app, the rules and the router are real."""

from __future__ import annotations

import asyncio
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

from app.online.flow import Releases
from app.online.helper import Helper
from tests.online import FAST, SHOP, STEPS, FakeModel, FakeSlots


def run(version, slots=None, meanwhile=None, cfg=FAST, steps=STEPS):
    """Run one release to its end. `meanwhile(releases, record)` is called again and again while it goes."""
    slots = slots or FakeSlots()

    async def go():
        releases = Releases(SHOP, slots, slots.web(), cfg, steps, Helper(FakeModel(), steps).explain)
        record = releases.start(version)
        async with asyncio.timeout(20):
            while releases.busy:
                if meanwhile:
                    await meanwhile(releases, record)
                await asyncio.sleep(0.01)
        await releases.close()
        return releases, record

    return asyncio.run(go())


def said(record, kind=None):
    return [e.text for e in record.thread if kind in (None, e.kind)]


def answers(status: int, version: str, only: str | None = None) -> FastAPI:
    """An app that says it is healthy and then answers everything, or one address, with this status."""
    app = FastAPI()

    @app.get("/health")
    def health():
        return {"version": version}

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    def anything(path: str):
        wrong = only is None or path == only
        return PlainTextResponse("no", status if wrong else 200, {"x-version": version})

    return app


def test_a_broken_release_is_taken_back_and_the_old_version_checked():
    got = []

    async def visit(releases, record):
        before = record.phase
        res = await releases.visit("GET", "/books/3")
        if record.phase == before:  # not a visit that was under way at the moment of a switch
            got.append((before, res.headers["x-version"], res.status_code))

    releases, r = run("1.2", meanwhile=visit)
    assert r.outcome == "taken_back"
    assert releases.router.history == ["v1", "v2", "v1"]
    verdicts = [c.decision.verdict.status for c in r.checks if c.decision]
    assert (
        verdicts == ["breach"] * 3 + ["healthy"] * 3
    )  # three bad ones, then three good ones of the old version
    assert {c.visitor_got for c in r.checks if c.serving == "v2"} == {"1.2"}
    assert r.checks[-1].visitor_got == "1.0"
    asked = [(c.windows["v1"].requests, c.windows["v2"].requests) for c in r.checks]
    learning = sum(c.decision is None for c in r.checks)
    assert (
        asked == [(25, 0)] * learning + [(25, 25)] * 6
    )  # nothing is known about the new version and then ignored
    # What a real visitor got at that moment, not only what the guardian says.
    assert {v for phase, v, _ in got if phase in ("deploying", "learning")} == {"1.0"}
    assert ("watching", "1.2", 500) in got
    assert {(v, s) for phase, v, s in got if phase == "recovering"} == {("1.0", 200)}


def test_the_suspect_is_the_file_that_the_errors_name():
    _, r = run("1.2")
    finding = next(e for e in r.thread if e.kind == "finding")
    facts = {f.key: f for f in r.facts()}
    assert finding.basis == "direct" and "book_page.py" in finding.text
    assert facts[finding.facts[0]].title.startswith("book_page.py")
    log = next(f for f in facts.values() if f.kind == "log")
    assert "AttributeError" in log.title and "/books/3, /books/6, /books/9, /books/12" in log.lines[0]
    assert r.thread[-1].who == "helper" and r.thread[-1].basis == "reading"


def test_a_good_release_is_called_good_and_the_old_version_put_back():
    releases, r = run("1.1")
    assert r.outcome == "good"
    assert releases.router.history == ["v1", "v2", "v1"]
    assert "stayed good for 8 checks" in said(r, "good")[-1]
    assert not said(r, "finding")


def test_a_release_is_not_called_good_while_a_bad_check_is_open():
    slots = FakeSlots()

    async def break_it_at_the_end(releases, record):
        if len(record.checks) >= FAST.baseline_windows + STEPS.watch_windows - 1:
            slots.instead["b"] = answers(500, "1.1")

    _, r = run("1.1", slots, break_it_at_the_end)
    assert r.outcome == "taken_back"


def test_a_version_that_never_starts_is_never_served():
    releases, r = run("1.2", FakeSlots(never=("1.2",)))
    assert r.outcome == "never_served" and releases.router.history == ["v1"]
    assert "No visitor was ever sent to it" in said(r)[-1]
    assert r.checks == []


def test_a_deploy_that_hangs_is_cancelled():
    slots = FakeSlots()

    async def still_going(slot, deploy_id):
        return "update_in_progress"

    slots.status = still_going
    releases, r = run("1.2", slots, steps=replace(STEPS, deploy_timeout_s=0.3))
    assert r.outcome == "never_served" and slots.cancelled == ["b:1.2"]
    assert releases.router.history == ["v1"]


@pytest.mark.parametrize("status", [404, 500])
def test_a_version_that_fails_its_first_try_is_never_served(status):
    slots = FakeSlots()
    slots.instead["b"] = answers(status, "1.2", only="checkout")
    releases, r = run("1.2", slots)
    assert r.outcome == "never_served" and releases.router.history == ["v1"]
    assert f"POST /checkout gave: {status}" in said(r)[-1]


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
    assert releases.router.active == "v1"  # going back is still harmless
    assert said(r)[-1].startswith("Unresolved, needs a person.") and "probably not to blame" in said(r)[-1]
    assert not any("Recovered" in t for t in said(r))


def test_the_serving_version_is_put_back_if_it_is_missing():
    slots = FakeSlots(a="1.1")
    _, r = run("1.2", slots)
    assert slots.deployed == [("a", "1.0"), ("b", "1.2")]
    assert r.outcome == "taken_back"


def test_trouble_in_the_guardian_ends_the_release_without_a_result(monkeypatch):
    async def broken(self, r, starts):
        if self.router.active == "v2":
            raise KeyError("oops")
        return await check(self, r, starts)

    check = Releases._check
    monkeypatch.setattr(Releases, "_check", broken)
    releases, r = run("1.2")
    assert (r.phase, r.outcome) == ("ended", "stopped")
    assert releases.router.active == "v1"
    assert "without a result" in said(r)[-1] and not any(e.pending for e in r.thread)


def test_only_one_release_at_a_time():
    async def another(releases, record):
        with pytest.raises(RuntimeError, match="still going"):
            releases.start("1.1")

    run("1.1", meanwhile=another)


def test_an_app_with_too_few_requests_to_judge_is_refused():
    slots = FakeSlots()
    with pytest.raises(ValueError, match="needs 26"):
        Releases(SHOP, slots, None, replace(FAST, min_requests=26))


def test_every_judged_check_asks_both_versions_the_same_and_every_book_gets_a_turn():
    _, r = run("1.1")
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
    ):
        assert part in plan

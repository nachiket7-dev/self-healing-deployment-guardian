"""The guardian stops and starts again: what it still knows, and what it does not claim. Also with a real database."""

from __future__ import annotations

import asyncio
import os
import ssl
import time
from dataclasses import replace

import pytest

from app.online.flow import Refused, Releases
from app.online.helper import Helper
from app.online.places import Closed
from app.online.record import Record
from app.online.store import Postgres, Saved, StoreError
from tests.online import FAST, SHOP, STEPS, FakeModel, FakeSlots, Shelf, follow, guardian, keep, said, usual


async def until(releases, record, phase):
    async with asyncio.timeout(20):
        while record.phase != phase:
            await asyncio.sleep(0.01)


@pytest.mark.parametrize("kindly", [True, False])
def test_a_restart_in_the_middle_of_a_watch_is_never_called_a_success(kindly):
    slots, shelf = FakeSlots(), Shelf()

    async def go():
        before = await guardian(slots, shelf)
        r = before.start("1.1")
        await until(before, r, "watching")
        await asyncio.sleep(0.05)  # what was said last has been written
        if kindly:
            await before.close()  # Render asks it to stop
        else:  # it is gone from one moment to the next
            rows = dict(shelf.rows)
            await before.close()
            shelf.rows = rows

        after = await guardian(slots, shelf)
        assert after.last.id == r.id and after.last.phase == "ended" and after.last.outcome == "interrupted"
        assert "Whether 1.1 is good is not known. Visitors are on 1.0" in said(after.last)[-1]
        assert (await after.places.visit("GET", "/")).headers["x-version"] == "1.0"
        assert not any(e.pending for e in after.last.thread)
        await after.close()  # and that it was cut off is written down too
        [saved] = await shelf.load("bookshop", 1)
        assert (saved.outcome, saved.shown["phase"]) == ("interrupted", "ended")

    asyncio.run(go())


def test_a_restart_changes_nothing_about_what_was_kept_and_what_was_recorded():
    slots, shelf = FakeSlots(), Shelf()

    async def go():
        before = await guardian(slots, shelf)
        await follow(before, before.start("1.1"), keep)
        broken = await follow(before, before.start("1.2"))
        await before.close()

        after = await guardian(slots, shelf)
        assert after.serving == "1.1" and [r.outcome for r in after.all] == ["taken_back", "kept"]
        assert (await after.places.visit("GET", "/")).headers["x-version"] == "1.1"
        assert broken.suggestion.answer is None and after.last.suggestion.answer == "expired"
        broken.suggestion.answer = "expired"  # the one thing that a restart does change
        assert after.last.shown() == broken.shown()
        said = await Helper(FakeModel(), STEPS).answer(after.last, "Why did only some books fail?")
        assert said.text == "Some books have no subtitle."  # it can still be asked about
        third = await follow(after, after.start("1.0"), keep)
        assert third.outcome == "kept" and after.serving == "1.0"
        await after.close()

    asyncio.run(go())


def test_the_version_that_was_kept_is_known_however_long_ago_that_was():
    slots, shelf = FakeSlots(), Shelf()
    steps = replace(STEPS, history=1)

    async def go():
        before = await guardian(slots, shelf, steps=steps)
        await follow(before, before.start("1.1"), keep)
        await follow(before, before.start("1.2"))
        await before.close()
        after = await guardian(slots, shelf, steps=steps)
        assert after.serving == "1.1" and [r.version for r in after.all] == ["1.2"]
        await after.close()

    asyncio.run(go())


class Broken(Shelf):
    """A database that takes its time and then fails, until it is repaired."""

    def __init__(self, wait_s: float = 0, tries: int = 1000):
        super().__init__()
        self.wait_s, self.left = wait_s, tries

    async def fail(self):
        self.left -= 1
        if self.left >= 0:
            await asyncio.sleep(self.wait_s)
            raise StoreError("The database could not be used (Test).")

    async def save(self, app, saved):
        await self.fail()
        await super().save(app, saved)

    async def load(self, app, most):
        await self.fail()
        return await super().load(app, most)


@pytest.mark.parametrize("wait_s", [0, 1])
def test_a_release_never_waits_for_the_database_and_goes_on_without_it(wait_s):
    async def go():
        shelf = Broken(wait_s)
        releases = await guardian(FakeSlots(), shelf)
        assert releases.ready and "before the last restart are missing here" in releases.trouble
        r = await follow(releases, releases.start("1.2"))
        assert r.outcome == "taken_back" and "may be missing here after a restart" in releases.trouble
        assert r.thread[-1].at_s < 4
        shelf.left = 0  # it works again, and what could not be written is written when the guardian stops
        await releases.close()
        [saved] = await shelf.load("bookshop", 9)
        assert saved.outcome == "taken_back" and "missing here" in releases.trouble

    asyncio.run(go())


def test_a_database_that_was_only_slow_to_wake_up_is_asked_again():
    async def go():
        shelf = Broken(tries=STEPS.load_tries - 1)
        releases = await guardian(FakeSlots(), shelf)
        assert releases.ready and releases.trouble is None
        await releases.close()

    asyncio.run(go())


def test_a_record_from_an_older_guardian_does_not_stop_the_new_one():
    shown = usual("1.1")[1].shown()

    async def go():
        shelf = Shelf()
        await shelf.save("bookshop", Saved(1, "kept", "b", {"something": "else"}))
        await shelf.save("bookshop", Saved(2, "good", None, shown))
        releases = await guardian(FakeSlots(), shelf)
        assert [r.version for r in releases.all] == ["1.1"] and releases.serving == "1.0"
        await releases.close()

    asyncio.run(go())


# -- a restart without a database: the guardian does not know any more that a version was kept -------------------------
def test_visitors_still_get_the_right_version_if_it_runs_in_the_other_place():
    async def go():
        releases = await guardian(FakeSlots(a="1.2", b="1.0"))
        both = await asyncio.gather(
            *(releases.places.visit("GET", "/") for _ in range(2))
        )  # at the same moment
        assert [res.headers["x-version"] for res in both] == ["1.0", "1.0"]
        await releases.close()

    asyncio.run(go())


def test_a_place_that_is_only_asleep_does_not_mean_that_the_shop_is_closed():
    async def go():
        slots = FakeSlots(a="1.2", b=None)
        releases = await guardian(slots)
        assert (await releases.places.visit("GET", "/")).status_code == 502  # like any place that is asleep
        slots.running["b"] = "1.0"
        assert (await releases.places.visit("GET", "/")).headers["x-version"] == "1.0"
        await releases.close()

    asyncio.run(go())


def test_nobody_gets_a_version_that_the_guardian_does_not_vouch_for():
    async def go():
        slots = FakeSlots(a="1.2", b="1.1")
        releases = await guardian(slots)
        with pytest.raises(Closed, match="1.0 is not running"):
            await releases.places.visit("GET", "/books/3")
        r = await follow(releases, releases.start("1.1"), keep)  # which puts 1.0 back first
        assert r.outcome == "kept" and slots.deployed[0] == ("a", "1.0")
        assert (await releases.places.visit("GET", "/books/3")).headers["x-version"] == "1.1"
        await releases.close()

    asyncio.run(go())


def test_nothing_starts_before_it_is_known_which_version_was_kept():
    async def go():
        slots = FakeSlots()
        releases = Releases(SHOP, slots, slots.web(), FAST, STEPS)
        with pytest.raises(Refused, match="still reading"):
            releases.start("1.1")

    asyncio.run(go())


def test_a_release_that_an_older_guardian_saved_does_not_say_whom_its_helper_blamed():
    shown = usual("1.2")[1].shown()
    older = {name: value for name, value in shown.items() if name != "blamed"}
    now = Record.from_past(SHOP, shown).shown()
    assert now["blamed"] == "c1"
    # The page tells by that how good the helper was that explained it.
    assert Record.from_past(SHOP, older).shown() == now | {"blamed": None}


# -- a real Postgres, if there is one (CI starts one) ------------------------------------------------------------------
DATABASE = os.getenv("TEST_DATABASE_URL", "")
real = pytest.mark.skipif(not DATABASE, reason="TEST_DATABASE_URL is not set")


def app_name() -> str:
    return f"test-{time.time_ns()}"  # so that every test has its own rows


@real
def test_the_database_gives_back_exactly_what_was_saved():
    shown = usual("1.2")[1].shown() | {"title": "Emoji 📚, “quotes” and ünïcode"}

    async def go():
        db, app = Postgres(DATABASE, "one"), app_name()
        number = time.time_ns() // 1000
        await db.load(app, 5)
        await db.save(app, Saved(number, "taken_back", None, shown))
        await db.save(app, Saved(number, "kept", "b", shown))  # the same one again, a moment later
        [saved] = await db.load(app, 5)
        assert (saved.id, saved.outcome, saved.slot) == (number, "kept", "b")
        assert list(saved.shown["facts"]) == list(shown["facts"])  # in the same order too
        assert Record.from_past(SHOP, saved.shown).shown() == Record.from_past(SHOP, shown).shown()

    asyncio.run(go())


@real
def test_the_database_gives_the_newest_ones_and_the_last_that_was_kept():
    async def go():
        db, app, first = Postgres(DATABASE, "one"), app_name(), time.time_ns() // 1000
        await db.load(app, 1)
        for i, outcome in enumerate(["kept", "kept", "good", "taken_back", "good"]):
            await db.save(app, Saved(first + i, outcome, None, {}))
        assert [s.id - first for s in await db.load(app, 2)] == [4, 3, 1]
        assert await db.load(app_name(), 2) == []

    asyncio.run(go())


@real
def test_a_guardian_that_is_about_to_stop_cannot_change_what_the_new_one_has_taken_over():
    async def go():
        old, new = Postgres(DATABASE, "old"), Postgres(DATABASE, "new")
        app, number = app_name(), time.time_ns() // 1000
        await old.load(app, 5)
        await old.save(app, Saved(number, None, None, {}))
        await new.load(app, 5)
        await new.save(app, Saved(number, "interrupted", None, {}))
        await old.save(app, Saved(number, "good", None, {}))
        assert [s.outcome for s in await new.load(app, 5)] == ["interrupted"]

    asyncio.run(go())


@real
def test_a_whole_restart_with_the_real_database(monkeypatch):
    monkeypatch.setattr(SHOP, "key", app_name())
    slots = FakeSlots()

    async def go():
        before = await guardian(slots, Postgres(DATABASE, "one"))
        await follow(before, before.start("1.1"), keep)
        await before.close()
        after = await guardian(slots, Postgres(DATABASE, "two"))
        assert after.trouble is None and after.serving == "1.1" and after.last.outcome == "kept"
        assert (await after.places.visit("GET", "/")).headers["x-version"] == "1.1"
        await after.close()

    asyncio.run(go())


@pytest.mark.parametrize("options", ["?sslmode=require&channel_binding=require", ""])
def test_the_database_has_to_prove_who_it_is(options):
    db = Postgres(f"postgresql://me:secret@db.test/name{options}", "one")
    assert db._address == "postgresql://me:secret@db.test/name"
    assert db._tls.verify_mode == ssl.CERT_REQUIRED and db._tls.check_hostname


def test_trouble_with_the_database_never_shows_its_address(monkeypatch):
    async def go():
        await Postgres("postgresql://me:secret@127.0.0.1:1/name", "one").load("bookshop", 1)

    with pytest.raises(StoreError) as err:
        asyncio.run(go())
    assert (
        "could not be used" in str(err.value)
        and "secret" not in str(err.value)
        and "127" not in str(err.value)
    )

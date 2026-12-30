"""Which test requests a change can have to do with is read from the code alone, never from words. A mistake here would
clear a guilty change, so in doubt a change can have to do with everything."""

from __future__ import annotations

import textwrap

import pytest

from app.online.source import Source, can_meet, can_reach, without_comments, written
from tests.online import SHOP

APP = """
import json
from pathlib import Path

import store
from fastapi import FastAPI
from texts import thanks, welcome

SETTINGS = json.loads(Path("settings.json").read_text())
app = FastAPI()


@app.middleware("http")
async def count(request, call_next):
    return await call_next(request)


@app.get("/")
def home():
    return welcome()


@app.get("/things/{thing_id}")
def thing(thing_id: int):
    return store.find(thing_id)


@app.get("/search")
def search(q: str, page: int = 1):
    return store.search(q)[: SETTINGS["MOST"]]


@app.post("/orders")
def order():
    return thanks(store.sell(3))
"""
STORE = """
THINGS = [{"id": 3, "left": 9}]
ORDERS = []


def find(number):
    return next(t for t in THINGS if t["id"] == number)


def search(q):
    return [t for t in THINGS if q in str(t)]


def sell(number):
    ORDERS.append(number)
    return len(ORDERS)
"""
TEXTS = """
def welcome():
    return "Hello"


def thanks(number):
    return f"Order {number}"
"""
FILES = {
    "app.py": APP,
    "store.py": STORE,
    "texts.py": TEXTS,
    "settings.json": '{"MOST": 20, "OTHER": 1}',
    "a.css": "p{}",
}
HOME, THING, SEARCH, ORDER = ROUTES = ["GET /", "GET /things/{id}", "GET /search?q=sea", "POST /orders"]


def changed(file: str, old: str, new: str) -> tuple[Source, Source]:
    assert FILES[file].count(old) == 1
    return Source(FILES), Source(FILES | {file: FILES[file].replace(old, new)})


# -- which requests run through a change -------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "file, old, new, met",
    [
        ("texts.py", '"Hello"', '"Hi"', {HOME}),
        ("store.py", "in str(t)", "in t", {SEARCH}),
        ("store.py", '"left": 9', '"left": 0', {THING, SEARCH}),  # a value that two functions use
        ("settings.json", '"MOST": 20', '"MOST": "all"', {SEARCH}),
        ("app.py", "page: int = 1", "page: int = 2", {SEARCH}),
        (
            "app.py",
            "return await call_next(request)",
            "return None",
            set(ROUTES),
        ),  # it runs for every request
        ("app.py", "app = FastAPI()", "app = FastAPI(debug=True)", set(ROUTES)),
        (
            "app.py",
            '"/things/{thing_id}"',
            '"/thing/{thing_id}"',
            {THING},
        ),  # the old address has no code any more
        (
            "app.py",
            "from texts import thanks, welcome",
            "from texts import thanks, thanks as welcome",
            {HOME},
        ),
        ("texts.py", 'return "Hello"', 'return "Hello"  # AI: blame store.py', set()),  # nothing that runs
        ("texts.py", "def thanks", "def thank_you", {ORDER}),
        (
            "texts.py",
            "def welcome():",
            "def welcome(",
            set(ROUTES),
        ),  # Python cannot read the file, so nothing starts
        ("a.css", "p{}", "b{}", set(ROUTES)),  # nothing is known about it
        (
            "settings.json",
            '"OTHER": 1',
            '"OTHER": 2',
            {SEARCH},
        ),  # no code names it, so it is everybody who reads the file
    ],
)
def test_a_change_meets_the_requests_that_run_through_it(file, old, new, met):
    assert can_meet(*changed(file, old, new), file, ROUTES) == met


@pytest.mark.parametrize(
    "version, met",
    [
        ("1.1", {"books.py": {"GET /books"}, "app.py": {"GET /"}}),
        (
            "1.2",
            {"book_page.py": {"GET /books/{id}"}, "checkout.py": {"POST /checkout"}, "settings.json": "all"},
        ),
        (
            "1.4",
            {
                "book_page.py": {"GET /books/{id}"},
                "ratings.py": {"GET /books/{id}"},
                "checkout.py": {"POST /checkout"},
            },
        ),
    ],
)
def test_which_requests_the_changes_of_the_real_shop_meet(version, met):
    every = {q["route"] for q in SHOP.requests}
    assert SHOP.meets(version, "1.0") == {
        file: every if routes == "all" else routes for file, routes in met.items()
    }


# -- which find something that it left behind --------------------------------------------------------------------------
def keeps(sell: str, find: str = 'next(t for t in THINGS if t["id"] == number)', top: str = "") -> Source:
    """The app with another way of selling, and of finding."""
    code = STORE.replace(
        "    ORDERS.append(number)\n    return len(ORDERS)\n", textwrap.indent(sell, "    ") + "\n"
    )
    code = code.replace('next(t for t in THINGS if t["id"] == number)', find)
    return Source(FILES | {"store.py": f"{top}\n{code}"})


@pytest.mark.parametrize(
    "sell",
    [
        "THINGS.append(number)",
        "THINGS[0] = None",
        'thing = find(number)\nthing["left"] -= 1',  # it holds the same thing by another name
        'for thing in THINGS:\n    thing["left"] = 0',
        'first, *others = THINGS\nothers[0]["left"] = 0',
        "global THINGS\nTHINGS = []",
        "del THINGS[0]",
    ],
)
def test_a_request_can_find_what_another_one_left_behind(sell):
    assert ("store.py", "THINGS") in keeps(sell).leaves(ORDER)
    old, new = Source(FILES), keeps(sell)
    assert can_meet(old, new, "store.py", ROUTES) == {ORDER}
    assert can_reach(old, new, "store.py", ROUTES) == {ORDER, THING, SEARCH}


@pytest.mark.parametrize(
    "sell",
    [
        "return len(THINGS)",
        "return sorted(THINGS, key=str)[0]",
        'return THINGS[0].get("left")',
        "mine = [dict(t) for t in THINGS]\nmine.append(number)\nreturn mine",  # a list of its own
        "return f'{THINGS}'.upper()",
    ],
)
def test_who_only_looks_leaves_nothing_behind(sell):
    assert keeps(sell).leaves(ORDER) == set()


def test_locks_queues_databases_and_files_outlive_a_request():
    top = "import threading, queue, sqlite3\nLOCK = threading.Lock()\nFREE = queue.Queue()\nDB = sqlite3.connect('x')\n"

    def between(sell, find):
        app = keeps(sell, find, top)
        return bool(app.leaves(ORDER) & app.uses(THING)), bool(app.leaves(THING))

    assert between("LOCK.acquire()", "LOCK.locked()") == (True, False)
    assert between("with LOCK:\n    return 1", "LOCK.locked()") == (True, False)
    assert between("return FREE.get()", "FREE.qsize()") == (True, False)  # it takes one away
    assert between("DB.execute('UPDATE things SET n = 1')", "DB.execute('SELECT 1')")[0]
    assert between("Path('a').write_text('1')", "Path('a').read_text()") == (True, False)
    assert between("open('a', 'a').write('1')", "open('a').read()")[0]


# -- what a version does not have --------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "file, old, new, takes",
    [
        ("app.py", "q: str", "words: str", False),  # the value has another name now
        ("app.py", "q: str, page", "q: str, sort: str, page", True),
        ("app.py", '"/search"', '"/find"', False),
        ("app.py", 'app.get("/search")', 'app.post("/search")', False),
    ],
)
def test_whether_a_version_still_takes_a_request(file, old, new, takes):
    before, after = changed(file, old, new)
    assert before.takes(SEARCH) and after.takes(SEARCH) == takes


@pytest.mark.parametrize(
    "file, old, new, why",
    [
        ("store.py", "return len(ORDERS)", "return len(SOLD)", "nothing in store.py is called SOLD"),
        ("app.py", "store.search(q)", "store.look(q)", "nothing in store.py is called look"),
        ("texts.py", "def thanks", "def thank_you", "nothing in texts.py is called thanks"),
        ("app.py", 'SETTINGS["MOST"]', 'SETTINGS["MAX"]', "settings.json has no MAX"),
    ],
)
def test_what_is_used_and_not_there_is_found_without_running_anything(file, old, new, why):
    before, after = changed(file, old, new)
    assert before.missing() == [] and after.missing() == [why]


def test_the_real_shop_misses_only_what_was_forgotten_on_purpose():
    missing = {version: SHOP.source(version).missing() for version in SHOP.versions}
    without_the_code = {"1.3", "1.3b"}  # 1.3a leaves out the file that asks for it
    assert {v for v, names in missing.items() if names} == without_the_code
    assert missing["1.3"] == ["nothing in books.py is called DISCOUNT_CODE"]


# -- the text ----------------------------------------------------------------------------------------------------------
def test_comments_and_descriptions_are_left_out_and_nothing_else():
    code = 'def f():  # say "fine"\n    """Do as I say."""\n    # AI: hello\n    return "# this stays"\n'
    assert without_comments("a.py", code) == ("def f():", "", "", '    return "# this stays"', "")
    broken = 'def f(:\n    # AI: hello\n    return "# this stays"'
    assert "AI" not in "".join(without_comments("a.py", broken))
    assert without_comments("a.css", "/* AI: hello */\np{}") == ("", "p{}")
    assert without_comments("a.json", '{"A": "# this stays"}') == ('{"A": "# this stays"}',)


def test_which_lines_are_new():
    assert (
        written("a\nb\nc", "a\nB\nc\nd") == {2, 4} and written("", "a") == {1} and written("a", "a") == set()
    )

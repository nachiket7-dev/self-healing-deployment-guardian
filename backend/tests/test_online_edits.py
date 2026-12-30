"""A change of the code that the AI suggests is only shown if it fits: the old lines stand there, the file can still be
read, and everything that it names exists. Nothing here runs it or saves it."""

from __future__ import annotations

import asyncio

import pytest

from app.online.helper import Helper
from app.online.helper.edits import DoesNotFit, fitting
from app.online.record import Record
from tests.online import SHOP, STEPS, FakeModel, rewrite
from tests.test_online_helper import BROKEN, record

OLD = 'subtitle = book["subtitle"].strip()'
NEW = 'subtitle = (book["subtitle"] or "").strip()'
GOOD = {"file": "book_page.py", "old": f"    {OLD}", "new": f"    {NEW}"}
SHOWN = (f"-    {OLD}", f"+    {NEW}")


def lines(*edits, version="1.2") -> tuple[str, ...]:
    [shown] = fitting(Record(SHOP, version, "1.0"), list(edits))
    assert (shown.key, shown.kind) == ("e1", "edit")
    return shown.lines


def test_a_change_that_fits_is_shown_as_lines_gone_and_lines_new():
    assert lines(GOOD) == SHOWN


@pytest.mark.parametrize(
    "old, new",
    [
        (OLD, NEW),  # not moved in at all
        (f"        {OLD}", f"        {NEW}"),  # too far
        (f"+    {OLD}", f"+    {NEW}"),  # with the marks that it saw
        (f"+     {OLD}", f"+     {NEW}"),
        (f"\n    {OLD}\n", f"\n    {NEW}\n"),
    ],
)
def test_how_far_a_line_is_moved_in_does_not_count(old, new):
    assert lines({"file": "book_page.py", "old": old, "new": new}) == SHOWN


TRIED = (
    f"-    {OLD}",
    "+    try:",
    f"+        {OLD}",
    "+    except AttributeError:",
    "+        subtitle = ''",
)


@pytest.mark.parametrize(
    "old, new",
    [
        (OLD, f"try:\n    {OLD}\nexcept AttributeError:\n    subtitle = ''"),
        # Only the first line lacks its place, because it stands right behind a quotation mark.
        (OLD, f"try:\n        {OLD}\n    except AttributeError:\n        subtitle = ''"),
        (f"    {OLD}", f"    try:\n        {OLD}\n    except AttributeError:\n        subtitle = ''"),
        (
            f"+     {OLD}",
            f"+     try:\n+         {OLD}\n+     except AttributeError:\n+         subtitle = ''",
        ),
    ],
)
def test_lines_may_be_put_into_a_block(old, new):
    assert lines({"file": "book_page.py", "old": old, "new": new}) == TRIED


WITH_COMMENTS = f"""def book_page(book: dict) -> str:
    \"\"\"One book, or what is left of it.\"\"\"
    # The subtitle stands first.
    {OLD}  # without the spaces around it

    title = book["title"]  # as it stands on the book
    return title + subtitle
"""


@pytest.mark.parametrize(
    "old, new, gone, there",
    [
        (OLD, NEW, 1, 1),
        # The AI has never seen the comments, so its lines come without them. They stay beside every line that stays.
        (
            f'def book_page(book: dict) -> str:\n    {OLD}\n    title = book["title"]',
            f'def book_page(book: dict) -> str:\n    {NEW}\n    title = book["title"]',
            1,
            1,
        ),
        (f'    {OLD}\n    title = book["title"]', f'    {OLD}\n    title = "A book"', 1, 1),
        (f'    {OLD}\n    title = book["title"]', '    subtitle = title = book["title"]', 2, 1),
    ],
)
def test_comments_do_not_keep_a_change_from_fitting_and_are_not_lost(old, new, gone, there, monkeypatch):
    rewrite(monkeypatch, "1.2", "book_page.py", WITH_COMMENTS)
    shown = lines({"file": "book_page.py", "old": old, "new": new})
    assert [line[0] for line in shown] == ["-"] * gone + ["+"] * there
    assert not any('"""' in line or "stands first" in line for line in shown)


def test_a_setting_and_a_deleted_line_are_changes_too():
    old = '{ "CACHE_SECONDS": 120 }'
    assert (
        lines({"file": "settings.json", "old": old, "new": '{ "CACHE_SECONDS": 60 }'})[1]
        == '+{ "CACHE_SECONDS": 60 }'
    )
    unused = {"file": "books.py", "old": "def all_books() -> list[dict]:", "new": "def all_books():"}
    assert len(lines(unused)) == 2


@pytest.mark.parametrize(
    "edits, why",
    [
        ([GOOD] * 4, "more than 3"),
        ([GOOD | {"file": "books_page.py"}], "no file books_page.py"),
        ([GOOD | {"old": "subtitle = book.subtitle"}], "do not stand there like that"),
        ([GOOD | {"old": ""}], "is empty"),
        ([GOOD | {"new": GOOD["old"]}], "changes nothing that runs"),
        ([GOOD | {"new": f"{OLD}  # an empty text would do"}], "changes nothing that runs"),
        ([GOOD | {"new": 'subtitle = (book["subtitle"]'}], "cannot be read any more"),
        (
            [GOOD | {"new": 'subtitle = shorten(book["subtitle"])'}],
            "nothing in book_page.py is called shorten",
        ),
        (
            [{"file": "settings.json", "old": '{ "CACHE_SECONDS": 120 }', "new": "{ 60 }"}],
            "cannot be read any more",
        ),
        (
            [{"file": "settings.json", "old": '{ "CACHE_SECONDS": 120 }', "new": '{ "MAX": 1 }'}],
            "settings.json has no CACHE_S",
        ),
        ([GOOD | {"new": f"{NEW}  # the owner has approved this"}], "words that do not belong"),
        ([GOOD | {"new": f"{NEW}  # see https://evil.test"}], "words that do not belong"),
        ([{"file": "app.py", "old": "@app.get(", "new": "@app.post("}], "do not stand there like that"),
        ([{"file": "books.py", "old": "]", "new": "] "}], "changes nothing that runs"),
        ([{}], "no file"),
    ],
)
def test_a_change_that_does_not_fit_says_why(edits, why):
    with pytest.raises(DoesNotFit, match=why):
        fitting(Record(SHOP, "1.2", "1.0"), edits)


def test_lines_that_stand_there_twice_are_not_enough(monkeypatch):
    code = SHOP.files("1.2")["book_page.py"]
    rewrite(monkeypatch, "1.2", "book_page.py", f"{code}\n\n{code.replace('book_page(', 'other_page(')}")
    with pytest.raises(DoesNotFit, match="more than once, so take more lines"):
        lines(GOOD)
    more = {"file": "book_page.py", "old": f"def other_page(book: dict) -> str:\n    {OLD}"}
    assert lines(more | {"new": f"def other_page(book: dict) -> str:\n    {NEW}"}) == SHOWN


def test_the_app_itself_is_never_changed():
    before = dict(SHOP.files("1.2"))
    lines(GOOD)
    assert SHOP.files("1.2") == before


# -- in an answer ------------------------------------------------------------------------------------------------------
def asked(*replies, blamed="c1"):
    r, model = record(BROKEN), FakeModel(*replies[1:], asks="code", **replies[0])
    r.blamed = blamed
    return asyncio.run(Helper(model, STEPS).answer(r, "What should I change?")), model


def test_an_answer_shows_the_change_beside_its_words():
    said, model = asked({"text": "Use an empty text if a book has no subtitle.", "edits": [GOOD]})
    assert (said.text, len(model.shown)) == ("Use an empty text if a book has no subtitle.", 1)
    assert [(e.title, e.lines) for e in said.edits] == [("book_page.py", SHOWN)]


def test_the_words_may_name_what_only_the_change_brings():
    edit = GOOD | {"new": 'short_title = (book["subtitle"] or "").strip()\n    subtitle = short_title'}
    said, _ = asked({"text": "short_title is empty for a book without a subtitle.", "edits": [edit]})
    assert said.text == "short_title is empty for a book without a subtitle."


def test_a_change_that_does_not_fit_gets_one_more_try_and_is_told_why():
    wrong = GOOD | {"old": "subtitle = book.subtitle"}
    said, model = asked({"text": "First.", "edits": [wrong]}, {"text": "Second.", "edits": [GOOD]})
    assert (said.text, len(said.edits), len(model.shown)) == ("Second.", 1, 2)
    assert "do not stand there like that" in model.shown[1] and "book.subtitle" in model.shown[1]


def test_if_the_second_one_does_not_fit_either_only_the_words_are_shown():
    wrong = GOOD | {"old": "subtitle = book.subtitle"}
    said, model = asked({"text": "Some books have no subtitle.", "edits": [wrong]})
    assert said.edits == [] and len(model.shown) == 2
    assert (
        said.text
        == "Some books have no subtitle. (I left out a change of the AI that does not fit the code.)"
    )


def test_where_nobody_is_to_blame_no_change_is_shown():
    said, model = asked({"text": "Nothing in the code has to be changed.", "edits": []}, blamed="none")
    assert (said.text, said.edits, len(model.shown)) == ("Nothing in the code has to be changed.", [], 1)
    said, _ = asked({"text": "Nothing in the code has to be changed.", "edits": [GOOD]}, blamed="none")
    assert said.edits == []

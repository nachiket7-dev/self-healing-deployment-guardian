"""Reading why a program could not start from what it printed."""

from __future__ import annotations

import subprocess
import sys

import pytest

from app.online.crash import last_words
from tests.online import CRASH, SHOP

FILES = SHOP.files("1.3")
WHY = "ImportError: cannot import name 'DISCOUNT_CODE' from 'books' (books.py) (checkout.py, line 3)"


def test_the_real_one_says_what_the_other_tests_take_for_granted(tmp_path):
    for name, text in FILES.items():
        (tmp_path / name).write_text(text)
    start = [sys.executable, "-m", "uvicorn", "app:app", "--port", "0"]
    out = subprocess.run(start, cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert out.returncode != 0
    assert last_words((out.stdout + out.stderr).splitlines(), FILES) == WHY == last_words(CRASH, FILES)


def test_only_a_whole_report_counts():
    assert last_words(CRASH[:-1], FILES) is None  # the last line has not arrived yet
    assert last_words([*CRASH, *CRASH[:4]], FILES) is None


def test_the_place_is_the_last_line_of_the_apps_own_code():
    lines = [
        "Traceback (most recent call last):",
        '  File "/srv/app.py", line 7, in <module>',
        "    json.loads(TEXT)",
        '  File "/usr/local/lib/python3.12/json/checkout.py", line 337, in decode',  # not the app's, despite its name
        "    raise JSONDecodeError()",
        "json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)",
    ]
    assert last_words(lines, FILES).endswith("Expecting value: line 1 column 1 (char 0) (app.py, line 7)")


def test_a_request_that_failed_is_not_why_it_stopped():
    lines = ["ERROR:    Exception in ASGI application", *CRASH, "ERROR:    [Errno 98] address already in use"]
    assert last_words(lines, FILES) == "ERROR: [Errno 98] address already in use"


@pytest.mark.parametrize("lines", [[], ["", "INFO:     Started server process [1]"]])
def test_nothing_is_made_up_when_it_said_nothing(lines):
    assert last_words(lines, FILES) is None


def test_a_long_message_does_not_push_the_place_out_and_no_key_is_shown():
    lines = [*CRASH[:-1], "ValueError: password=hunter2 " + "very long " * 50]
    words = last_words(lines, FILES)
    assert words.endswith("(checkout.py, line 3)") and "hunter2" not in words and len(words) < 160

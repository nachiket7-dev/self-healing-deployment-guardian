"""Finds out why a Python program could not start, from what it printed before it stopped."""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from pathlib import PurePath

from .record import clean

BEGIN = "Traceback (most recent call last):"
FRAME = re.compile(r'^\s*File "([^"]+)", line (\d+)')
LIBRARY = re.compile(r"/(site-packages|dist-packages|lib/python[\d.]*)/")
ROUTINE = re.compile(r"^(INFO|WARNING|DEBUG)\b")
FOLDERS = re.compile(r"(?:/[\w.@-]+)*/(?=[\w-]+\.\w)")  # /srv/books.py is books.py to the person who wrote it


def last_words(lines: Sequence[str], files: Collection[str]) -> str | None:
    """The error, and the line of the app's own code that it came from: ImportError: ... (checkout.py, line 3).

    `files` are the app's own files. Without an error report it is the last thing the program said, if anything."""
    begins = [
        i
        for i, line in enumerate(lines)
        # A web server also reports a request that failed. That program was running.
        if line.startswith(BEGIN) and "Exception in ASGI application" not in "".join(lines[max(i - 1, 0) : i])
    ]
    if not begins:
        said = [line for line in lines if line.strip() and not ROUTINE.match(line)]
        return clean(said[-1]) or None if said else None
    place = ""
    for line in lines[begins[-1] + 1 :]:
        if frame := FRAME.match(line):
            name = PurePath(frame[1]).name
            if name in files and not LIBRARY.search(frame[1]):
                place = f" ({name}, line {frame[2]})"
        elif line.strip() and not line[0].isspace():
            return clean(FOLDERS.sub("", line), 120) + place
    return None

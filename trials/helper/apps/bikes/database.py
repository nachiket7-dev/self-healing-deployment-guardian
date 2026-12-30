"""Reads and writes the database. Every running version of the app uses the same one."""

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

SETTINGS = json.loads(Path(__file__).with_name("settings.json").read_text())


def open_it() -> sqlite3.Connection:
    file = Path(os.environ["DATA_FOLDER"], SETTINGS["DATABASE"])
    db = sqlite3.connect(file, timeout=SETTINGS["PATIENCE_S"], isolation_level=None)
    db.row_factory = sqlite3.Row
    return db


def rows(query: str, *values) -> list[dict]:
    with closing(open_it()) as db:
        return [dict(row) for row in db.execute(query, values)]


def add(query: str, *values) -> int:
    """Adds one row and gives back its number."""
    with closing(open_it()) as db:
        return db.execute(query, values).lastrowid

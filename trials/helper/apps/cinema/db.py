"""Reads and writes the database. Every running version of the cinema uses the same one."""

import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

SETTINGS = json.loads(Path(__file__).with_name("settings.json").read_text())


def connect() -> sqlite3.Connection:
    wait_s = SETTINGS["DATABASE_WAIT_MS"] / 1000
    db = sqlite3.connect(os.environ["DATABASE"], timeout=wait_s, isolation_level=None)
    db.row_factory = sqlite3.Row
    return db


def ask(query: str, *values) -> list[dict]:
    with closing(connect()) as db:
        return [dict(row) for row in db.execute(query, values)]


def films() -> list[dict]:
    return ask("SELECT * FROM films ORDER BY starts")


def film(film_id: int) -> dict | None:
    return next(iter(ask("SELECT * FROM films WHERE id = ?", film_id)), None)


def sell(film_id: int, seats: int) -> int:
    """Takes the seats and gives back the number of the order. Until that is done nobody else can sell."""
    with closing(connect()) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("UPDATE films SET sold = sold + ? WHERE id = ?", (seats, film_id))
        time.sleep(0.04)  # a real cinema would wait for the bank here
        order = db.execute("INSERT INTO orders (film_id, seats) VALUES (?, ?)", (film_id, seats)).lastrowid
        db.execute("COMMIT")
    return order

"""Finds films by a part of their title."""

from db import SETTINGS, ask


def find(words: str) -> list[dict]:
    query = "SELECT * FROM films WHERE title LIKE ? ORDER BY title LIMIT ?"
    return ask(query, f"%{words}%", SETTINGS["SEARCH_RESULTS"])

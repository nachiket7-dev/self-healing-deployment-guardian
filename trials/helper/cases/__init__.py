"""The cases: releases of three small apps, each with one known reason why it went wrong.

In most of them one change of the release is to blame. In the others the release is innocent, and something outside it
went wrong at the same time. What is really wrong stands in `blame`, `truth` and `right`. Neither the fixed rules nor the
AI ever get to see these; a test checks that."""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.online.catalog import APPS, App

HERE = Path(__file__).resolve().parents[1]
NEW, OLD = "1.1", "1.0"  # every release has the same number, so that its name gives nothing away


@dataclass(frozen=True)
class Edit:
    """One change of a release."""

    file: str
    says: str  # what it is for, as the one who made it would put it. The AI reads this
    swaps: tuple[tuple[str, str], ...]  # old text, new text. The old text stands in the file exactly once


@dataclass(frozen=True)
class Outside:
    """Something that goes wrong while the new version has the visitors, and that is not its fault."""

    what: str  # one of the troubles in world.py
    after_s: float = 6  # from the moment that visitors get the new version
    lasts_s: float = 17
    at_once: bool = False  # it goes wrong before the new version is even tried


@dataclass(frozen=True)
class Case:
    key: str
    kind: str
    title: str  # the name of the release, as on the page
    edits: tuple[Edit, ...]
    truth: str  # what is really wrong
    right: str  # what an explanation has to say to be right, in words. The marks are given by this
    blame: str | None = None  # the changed file that broke it
    ends: str = "taken_back"  # or "never_served", if it does not get as far as a visitor
    outside: Outside | None = None

    @property
    def app(self) -> str:
        return self.key.split("-")[0]


@cache
def all_cases() -> dict[str, Case]:
    from . import bookshop, cinema, parcels

    return {c.key: c for part in (bookshop, cinema, parcels) for c in part.CASES}


def about(app: str) -> dict:
    """What the app is and which requests test it. The bookshop is the one that is online."""
    if app != "bookshop":
        return json.loads((HERE / "apps" / app / "about.json").read_text())
    known = json.loads((APPS / app / "app.json").read_text())
    return {k: known[k] for k in ("name", "about", "serving", "limits", "requests")}


def base(app: str) -> dict[str, str]:
    folder = APPS / app / "base" if app == "bookshop" else HERE / "apps" / app
    return {
        p.name: p.read_text()
        for p in sorted(folder.iterdir())
        if p.is_file() and p.name not in ("about.json", "films.json")
    }


def edited(text: str, edit: Edit) -> str:
    for old, new in edit.swaps:
        if text.count(old) != 1:
            raise ValueError(f"{edit.file} has {text.count(old)} times: {old}")
        text = text.replace(old, new)
    return text


@cache
def build(case: Case) -> App:
    """The app with this one release, put together the way the guardian reads its own apps: 1.1a is 1.1 without its
    first change, 1.1b without the second."""
    files = base(case.app)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder, case.app)
        for part in ("base", f"releases/{OLD}", f"releases/{NEW}"):
            (root / part).mkdir(parents=True)
        for name, text in files.items():
            (root / "base" / name).write_text(text)
        for edit in case.edits:
            (root / "releases" / NEW / edit.file).write_text(edited(files[edit.file], edit))
        releases = [
            {"version": OLD, "title": "The first version", "changes": {}},
            {"version": NEW, "title": case.title, "changes": {e.file: e.says for e in case.edits}},
        ]
        (root / "app.json").write_text(json.dumps(about(case.app) | {"releases": releases}))
        return App(root)

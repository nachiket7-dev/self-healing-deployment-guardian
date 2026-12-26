"""The apps this guardian may release, read from the `apps/` folder of this repository.

An app is a base and a few releases. A release is the base with some files replaced, so what a release changed is
worked out from the files themselves and cannot drift from what really runs."""

from __future__ import annotations

import difflib
import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

APPS = Path(__file__).resolve().parents[3] / "apps"


@dataclass(frozen=True)
class Change:
    file: str
    text: str  # what the change is for, in a sentence
    diff: tuple[str, ...]  # the changed lines, each starting with + or -


@dataclass(frozen=True)
class Call:
    """One test request. Every version gets the same ones at the same time."""

    route: str  # as people know it: GET /books/{id}
    method: str
    path: str


class App:
    def __init__(self, folder: Path):
        self.folder = folder
        self.key = folder.name
        about = json.loads((folder / "app.json").read_text())
        self.name: str = about["name"]
        self.about: str = about["about"]
        self.serving: str = about["serving"]
        self.requests: list[dict] = about["requests"]
        self.releases: dict[str, dict] = {r["version"]: r for r in about["releases"]}

    def files(self, version: str) -> dict[str, str]:
        """The source of a version, put together the way its image is."""
        if version != self.serving and version not in self.releases:
            raise ValueError(f"{self.name} has no version {version}.")
        folders = (self.folder / "base", self.folder / "releases" / version)
        return {p.name: p.read_text() for f in folders for p in sorted(f.iterdir()) if p.suffix != ".txt"}

    def changes(self, version: str) -> list[Change]:
        old, new = self.files(self.serving), self.files(version)
        texts = self.releases[version]["changes"]
        changed = {name for name in old.keys() | new.keys() if old.get(name) != new.get(name)}
        if changed != texts.keys():
            raise ValueError(f"app.json describes {sorted(texts)}, but {version} changes {sorted(changed)}.")
        return [
            Change(name, text, _diff(old.get(name, ""), new.get(name, ""))) for name, text in texts.items()
        ]

    @cached_property
    def calls(self) -> list[Call]:
        """One check's worth of requests, mixed so that every route is spread over the check."""
        spread = []
        for r in self.requests:
            method, path = r["route"].split(" ", 1)
            spread += [((k + 0.5) / r["count"], r["route"], method, path) for k in range(r["count"])]
        return [Call(route, method, path) for _, route, method, path in sorted(spread)]

    def round(self, index: int) -> list[Call]:
        """The requests of one check. Item numbers go on where the last check stopped, so every item gets its turn."""
        ids = {r["route"]: r["ids"] for r in self.requests if "ids" in r}
        turn = {r["route"]: index * r["count"] for r in self.requests}
        made = []
        for call in self.calls:
            path = call.path
            if call.route in ids:
                path = path.replace("{id}", str(turn[call.route] % ids[call.route] + 1))
            turn[call.route] += 1
            made.append(Call(call.route, call.method, path))
        return made

    def first_try(self) -> list[Call]:
        """Every route once."""
        return list({call.route: call for call in reversed(self.round(0))}.values())[::-1]


def _diff(old: str, new: str) -> tuple[str, ...]:
    lines = difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0)
    return tuple(line for line in lines if line[:1] in "+-" and line[:3] not in ("+++", "---"))


def load(key: str) -> App:
    return App(APPS / key)

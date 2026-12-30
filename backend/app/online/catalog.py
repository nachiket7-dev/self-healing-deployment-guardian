"""The apps this guardian may release, read from the `apps/` folder of this repository.

An app is a base and a few releases. A release is the base with some files replaced, so what a release changed is
worked out from the files themselves and cannot drift from what really runs. Each release also exists without one of
its changes, so that a broken one can be tried again without the change that broke it.

    python3 -m app.online.catalog bookshop      # every version there is an image of, for images.yml"""

from __future__ import annotations

import difflib
import json
import sys
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from string import ascii_lowercase

from ..domain.policy import PER_APP
from .source import Source, can_meet, can_reach, written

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
        self.first: str = about["serving"]  # what visitors get until someone keeps another version
        self.limits: dict[str, float] = about.get("limits", {})
        self.requests: list[dict] = about["requests"]
        self.releases: dict[str, dict] = {r["version"]: r for r in about["releases"]}  # to choose from
        if unknown := self.limits.keys() - set(PER_APP):
            raise ValueError(f"{self.name} may not set {sorted(unknown)} for itself.")
        # Worked out once. The guardian needs it again and again while it measures, and has little time to spare.
        self._sources: dict[str | tuple[str, str, str], Source] = {}
        self._made: dict[tuple[str, str], list[Change]] = {}
        self._meets: dict[tuple, dict[str, set[str]]] = {}
        self._wrote: dict[tuple[str, str, str], set[int]] = {}
        base = self._read("base")
        self._files = {version: base | self._read(f"releases/{version}") for version in self.releases}
        self.versions = dict(self.releases)  # everything that can be deployed
        for version in self.releases:
            self._add_without_one_change(version, base)
        for version in self.versions:
            self._must_be_true(version)

    def _read(self, folder: str) -> dict[str, str]:
        return {p.name: p.read_text() for p in sorted((self.folder / folder).iterdir()) if p.suffix != ".txt"}

    def _add_without_one_change(self, version: str, base: dict[str, str]) -> None:
        """1.2a is 1.2 without the first change that app.json lists for it, 1.2b without the second. A file that the
        release brought along cannot be left out, because its other files count on it. Nor can its only change."""
        changes = self.releases[version]["changes"]
        for letter, file in zip(ascii_lowercase, changes, strict=False):
            if file not in base or len(changes) == 1:
                continue
            name = f"{version}{letter}"
            if name in self.releases:
                raise ValueError(f"No release may be called {name}: that is {version} without one change.")
            self._files[name] = self._files[version] | {file: base[file]}
            self.versions[name] = {
                "title": f"{version} without the change in {file}",
                "changes": {other: text for other, text in changes.items() if other != file},
                "without": {"version": version, "file": file},
            }

    def without(self, version: str, file: str) -> str | None:
        """The same version without its change in this file, if there is one."""
        left_out = {"version": version, "file": file}
        return next((v for v, about in self.versions.items() if about.get("without") == left_out), None)

    def _must_be_true(self, version: str) -> None:
        described = self.versions[version]["changes"].keys()
        if (changed := _changed(self.files(self.first), self.files(version))) != described:
            raise ValueError(
                f"app.json describes {sorted(described)}, but {version} changes {sorted(changed)}."
            )

    def files(self, version: str) -> dict[str, str]:
        """The source of a version, put together the way its image is."""
        if version not in self.versions:
            raise ValueError(f"{self.name} has no version {version}.")
        return self._files[version]

    def source(self, version: str) -> Source:
        """The same, read as code."""
        if version not in self._sources:
            self._sources[version] = Source(self.files(version))
        return self._sources[version]

    def source_without(self, version: str, since: str, file: str) -> Source:
        """The same with one file as it was before, also if nobody may release it like that."""
        key = (version, since, file)
        if key not in self._sources:
            files, old = dict(self.files(version)), self.files(since)
            files.pop(file, None)
            self._sources[key] = Source(files | ({file: old[file]} if file in old else {}))
        return self._sources[key]

    def meets(self, version: str, since: str, later: bool = False) -> dict[str, set[str]]:
        """The kinds of test request that run through what each changed file changed. The code tells that, nothing else.
        With `later`, also those that find something that one of these left behind."""
        key = (version, since, later)
        if key not in self._meets:
            old, new, routes = self.source(since), self.source(version), [q["route"] for q in self.requests]
            how, made = can_reach if later else can_meet, self.changes(version, since)
            self._meets[key] = {c.file: how(old, new, c.file, routes) for c in made}
        return self._meets[key]

    def wrote(self, version: str, since: str, file: str) -> set[int]:
        """The numbers of the lines that are new in a file."""
        key = (version, since, file)
        if key not in self._wrote:
            self._wrote[key] = written(*(self.files(v).get(file, "") for v in (since, version)))
        return self._wrote[key]

    def changes(self, version: str, since: str) -> list[Change]:
        """What changes for someone who has the version `since`. That one's own changes are not in this version, so
        they are taken back, and that can break something too."""
        if (version, since) not in self._made:
            self._made[version, since] = self._look_for_changes(version, since)
        return self._made[version, since]

    def _look_for_changes(self, version: str, since: str) -> list[Change]:
        old, new = self.files(since), self.files(version)
        ours, theirs = self.versions[version]["changes"], self.versions[since]["changes"]
        made = []
        for name in dict.fromkeys((*ours, *theirs)):
            if old.get(name) == new.get(name):
                continue
            texts = [ours[name]] if name in ours else []
            if name in theirs:
                texts.append(f"Takes back the change of {since}: ‘{theirs[name]}’")
            made.append(Change(name, ". ".join(texts), _diff(old.get(name, ""), new.get(name, ""))))
        return made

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


def _changed(old: dict[str, str], new: dict[str, str]) -> set[str]:
    return {name for name in old.keys() | new.keys() if old.get(name) != new.get(name)}


def _diff(old: str, new: str) -> tuple[str, ...]:
    lines = difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0)
    return tuple(
        line for line in lines if line[:1] in "+-" and line[:3] not in ("+++", "---") and line[1:].strip()
    )


def load(key: str) -> App:
    return App(APPS / key)


if __name__ == "__main__":
    for version, about in load(sys.argv[1]).versions.items():
        left_out = about.get("without", {"version": version, "file": ""})
        print(version, left_out["version"], left_out["file"])

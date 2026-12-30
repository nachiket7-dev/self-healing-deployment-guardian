"""The two times that the helper was measured. Each time it was asked about forty releases of its own.

The first forty are known now: the helper was repaired by looking at what it had said about them. So whether the repair
helps can only be seen on new ones. Those of the second time were written after the last change to the helper."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import second
from cases import HERE, Case, all_cases

HELPER = ("helper/*.py", "source.py", "remains.py", "record.py", "catalog.py")  # in backend/app/online


@dataclass(frozen=True)
class Round:
    name: str
    home: Path  # what was recorded, and what came of it
    page: Path  # the pass mark and the result, in words
    cases: dict[str, Case]
    written: tuple[Path, ...]  # where the cases stand, and the apps that they are releases of

    @cached_property
    def recordings(self) -> Path:
        return self.home / "recordings"

    @cached_property
    def results(self) -> Path:
        return self.home / "results"

    def fingerprints(self) -> dict[str, str]:
        """Of everything that has to be fixed before the first question."""
        mark = self.page.read_text().split("## The pass mark")[1].split("## Result")[0]
        files = [
            f for part in self.written for f in ([part] if part.is_file() else sorted(part.rglob("*.*")))
        ]
        found = {"pass mark": hashlib.sha256(mark.strip().encode()), "cases": _hash(files)}
        found["recordings"] = _hash(sorted(self.recordings.glob("*.json")))
        return {name: h.hexdigest() for name, h in found.items()}


def helper_as_it_is(backend: Path) -> str:
    """The fingerprint of the helper itself, and of what it reads the code of an app with."""
    folder = backend / "app" / "online"
    return _hash(sorted(f for pattern in HELPER for f in folder.glob(pattern))).hexdigest()


def _hash(files: list[Path]):
    found = hashlib.sha256()
    for path in files:
        if "__pycache__" not in path.parts:
            found.update(path.name.encode() + b"\n" + path.read_bytes())
    return found


def _first() -> Round:
    folder = HERE / "cases"
    names = ("__init__.py", "bookshop.py", "cinema.py", "parcels.py")
    apps = [f for app in ("cinema", "parcels") for f in sorted((HERE / "apps" / app).rglob("*.*"))]
    written = (*(folder / name for name in names), *apps)
    return Round("first", HERE, HERE / "first.md", all_cases(), written)


def _second() -> Round:
    folder = HERE / "second"
    written = (*sorted(folder.glob("*.py")), *(HERE / "apps" / app for app in second.APPS))
    return Round("second", folder, HERE / "README.md", second.all_cases(), written)


FIRST, SECOND = _first(), _second()
EVERY = {**FIRST.cases, **SECOND.cases}


def round_of(key: str) -> Round:
    return FIRST if key in FIRST.cases else SECOND

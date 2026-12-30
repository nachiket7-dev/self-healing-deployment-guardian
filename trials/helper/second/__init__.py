"""The forty releases of the second measurement, with known answers like the first forty.

Two of the three apps are new. The same ten kinds of fault come twice each, by other ways than the first time, and ten
kinds that the helper had never been asked about come once each. All of this was written after the last change to the
helper."""

from __future__ import annotations

from functools import cache

from cases import Case

APPS = ("bikes", "trails")
KNOWN = (  # the kinds that the first forty had too
    "missing value",
    "wrong type",
    "setting",
    "renamed",
    "slow",
    "contract",
    "never starts",
    "used up",
    "rare",
    "shows elsewhere",
)


@cache
def all_cases() -> dict[str, Case]:
    from . import bikes, bookshop, trails

    return {c.key: c for part in (bookshop, bikes, trails) for c in part.CASES}

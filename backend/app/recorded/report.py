"""The part of docs/RESULTS.md about recordings of a real service. Worked out from the files, like the rest."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..domain.policy import PolicyConfig
from .record import PLANS
from .replay import RECORDINGS, Replay, load, replay, verdicts

WORDS = {
    "none": "no incident",
    "dismissed": "dismissed, no rollback",
    "resolved": "resolved",
    "open": "still open",
    "unresolved": "unresolved, needs a person",
    "would_roll_back": "would roll back",
    "unknown": "not known",
}


@dataclass(frozen=True)
class Item:
    replay: Replay
    status: list[str]  # every window against the limits, also after a replay had to stop

    @property
    def title(self) -> str:
        return self.replay.recording.title

    @property
    def requests(self) -> int:
        return sum(w.requests for w in self.replay.recording.windows)

    @property
    def failed(self) -> int:
        return sum(w.errors for w in self.replay.recording.windows)

    @property
    def first_bad_s(self) -> float | None:
        windows = self.replay.recording.windows
        return next((w.t_end_s for w, s in zip(windows, self.status, strict=True) if s == "breach"), None)

    @property
    def recovered_alone_s(self) -> float | None:
        """When the last bad window ended, if v2 kept serving and was healthy to the end."""
        windows = self.replay.recording.windows
        bad = [w.t_end_s for w, s in zip(windows, self.status, strict=True) if s == "breach"]
        stayed = windows[-1].version == "v2" and self.status[-1] == "healthy"
        return bad[-1] if bad and stayed else None


def items(cfg: PolicyConfig, folder: Path = RECORDINGS) -> dict[str, Item]:
    order = list(PLANS)
    names = sorted((p.stem for p in folder.glob("*.csv")), key=lambda n: (n not in order, *_place(order, n)))
    found = {}
    for name in names:
        recording = load(folder / f"{name}.csv")
        found[name] = Item(replay(recording, cfg), verdicts(recording, cfg))
    return found


def _place(order: list[str], name: str) -> tuple[int, str]:
    return (order.index(name) if name in order else 0, name)


def _at(seconds: float | None) -> str:
    return "none" if seconds is None else f"{seconds:g} s"


def _row(i: Item) -> list[str]:
    r, s = i.replay, i.replay.run.summary
    fault = r.recording.fault_start
    judged = {True: "yes", False: "**no**", None: "not known"}[r.as_expected]
    recovery = s.time_to_recovery_s
    return [
        i.title,
        fault if fault == "none" else "not known" if fault == "unknown" else f"{float(fault):g} s",
        _at(i.first_bad_s),
        _at(r.rollback.window.t_end_s if r.rollback else None),
        f"{recovery:g} s later"
        if recovery is not None
        else "not known"
        if r.stopped_at is not None
        else "n/a",
        f"{i.failed:,} of {i.requests:,}",
        WORDS[r.outcome].capitalize(),
        judged,
    ]


def _compared(found: dict[str, Item]) -> str:
    """The same release and the same traffic, with the guardian acting and without."""
    acting, alone = found.get("overload"), found.get("overload_unattended")
    if acting is None or alone is None:
        return ""
    bad = [sum(s == "breach" for s in i.status) for i in (acting, alone)]
    return (
        "### With the guardian, and without\n\n"
        "The two overload recordings are the same release under the same traffic. In one the guardian acted, in the "
        "other it only watched.\n\n"
        f"- With the guardian, {acting.failed:,} of {acting.requests:,} requests failed and {bad[0]} windows were bad.\n"
        f"- Without it, {alone.failed:,} of {alone.requests:,} requests failed and {bad[1]} windows were bad.\n\n"
        "That is one recording of each, so it shows what happened, not an average.\n\n"
    )


def _wrong(found: dict[str, Item]) -> str:
    lines = []
    for i in found.values():
        r = i.replay
        if r.as_expected is not False:
            continue
        asked = r.rollback.window.t_end_s if r.rollback else None
        if asked is not None and r.recording.should_end in ("none", "dismissed"):
            text = f"The guardian asks for a rollback at {asked:g} s, and it should not."
            if i.recovered_alone_s is not None and i.recovered_alone_s <= asked:
                text += " That window was also the last bad one: v2 got over it by itself."
            elif i.recovered_alone_s is not None:
                later = i.recovered_alone_s - asked
                text += f" v2 got over it by itself {later:g} s later."
        else:
            text = f"It should end as {WORDS[r.recording.should_end]}, and ended as {WORDS[r.outcome]}."
        lines.append(f"- **{i.title}.** {text}")
    if not lines:
        return "- Every recording that says how it should end, ended that way."
    return "\n".join(lines)


def section(cfg: PolicyConfig, table) -> str:
    found = items(cfg)
    head = ["Recording", "Fault began", "First bad window ended", "Rollback", "Recovery verified"]
    head += ["Failed requests", "The guardian's verdict", "Right?"]
    rows = table(head, [_row(i) for i in found.values()])
    details = "\n".join(f"- **{i.title}.** {i.replay.recording.about}" for i in found.values())
    made = sorted({i.replay.recording.made for i in found.values()})
    unknown = sum(i.replay.recording.fault_start == "unknown" for i in found.values())
    return f"""## On a real service that was really overloaded

Nothing in this part is simulated. v1, v2 and the router each ran in a process of their own and did real work, and every latency and failure was measured. No delay or error was injected: v2 got slow because more requests arrived than it could answer. Recorded {"; ".join(made)}. The files are in `backend/recordings/`, and `python -m app.cli replay <file>` shows one window by window.

{rows}

Times count from the start of the recording. "Not known" means exactly that: in {unknown} of {len(found)} recordings nobody can say when the fault began, so there is no detection delay to report. A rollback the guardian asks for in a recording that stayed on v2 did not happen, so what it would have done is not known either.

{details}

{_compared(found)}### What went badly

{_wrong(found)}
- **The router was not counting every failure.** The first recordings showed it: when v2 dropped a connection abruptly, the user got an error but the guardian never saw it. The simulator could not have shown this, because its failures are always tidy. The router was fixed and has a test. Those recordings were thrown away, and all five here were made afterwards from the same plans.

### What this part does not show

- **It is still our own service and our own traffic**, on one computer. It shows that the limits also work on latencies nobody scripted. It does not show how they would do in someone else's production.
- **Each recording was made once.** They are examples, not statistics.
- **We chose the mistakes in v2**, and how big they are. The plans were committed before the first recording was made, and not changed after."""


def headline(cfg: PolicyConfig) -> str:
    found = items(cfg)
    judged = [i for i in found.values() if i.replay.as_expected is not None]
    wrong = [i for i in judged if not i.replay.as_expected]
    text = (
        f"On {len(found)} recordings of a real service under real load, the guardian was right in "
        f"{len(judged) - len(wrong)} of {len(judged)}."
    )
    if wrong:
        names = " and ".join(f'"{i.title}"' for i in wrong)
        text += f" It was wrong on {names}: see [what went badly](docs/RESULTS.md#what-went-badly)."
    return text

"""Recordings of real telemetry, and feeding one to the guardian.

A recording is a CSV file with one row per window. Lines at the top that start with # say what it is.
The guardian judges it exactly as it judges a simulated or a live run.

A recording cannot react. If the guardian asks for a rollback and the recording shows traffic going back
to v1, it goes on and verifies the recovery. If the recording stayed on v2, the replay stops there: what a
rollback would have done is not known, and it says so instead of guessing.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, replace
from pathlib import Path

from ..domain.guardian import Decision, Guardian, TimelineEvent
from ..domain.policy import PolicyConfig, Window, compute_baseline, judge_window
from ..domain.router import RELEASE_VERSION, STABLE_VERSION
from ..runner import OUTCOME_ORDER, RunResult, baseline_decision, finalize
from ..sim.faults import FaultProfile
from ..sim.scenarios import Scenario

COLUMNS = ("index", "version", "requests", "errors", "p50_ms", "p95_ms")
HEADERS = ("title", "about", "made", "window_seconds", "fault_start", "should_end")
RECORDINGS = Path(__file__).resolve().parents[2] / "recordings"


class BadRecording(Exception):
    """The file cannot be used. The message says which line and why."""


@dataclass(frozen=True)
class Recording:
    name: str
    title: str
    about: str
    made: str  # when, and on what
    window_seconds: float
    fault_start: str  # seconds into the recording, "none", or "unknown"
    should_end: str  # what a perfect guardian would do: an outcome, or "unknown"
    windows: tuple[Window, ...]

    @property
    def fault_start_s(self) -> float | None:
        return None if self.fault_start in ("none", "unknown") else float(self.fault_start)

    @property
    def released_window(self) -> int | None:
        return next((w.index for w in self.windows if w.version == RELEASE_VERSION), None)


@dataclass(frozen=True)
class Replay:
    recording: Recording
    run: RunResult
    stopped_at: int | None  # the window where the guardian asked for a rollback that was never recorded

    @property
    def outcome(self) -> str:
        return "would_roll_back" if self.stopped_at is not None else self.run.summary.outcome

    @property
    def rollback(self) -> Decision | None:
        return next((d for d in self.run.decisions if d.action == "rollback"), None)

    @property
    def as_expected(self) -> bool | None:
        """None when the recording does not say how it should end."""
        want = self.recording.should_end
        if want == "unknown":
            return None
        if self.stopped_at is not None:  # rolling back was right if the fault was one to roll back
            return want in ("resolved", "unresolved")
        return self.outcome == want


def _number(row: dict[str, str], column: str, where: str) -> float:
    try:
        value = float(row[column])
    except (TypeError, ValueError):
        raise BadRecording(f"{where}: {column} is not a number ({row[column]!r})") from None
    if not math.isfinite(value) or value < 0:
        raise BadRecording(f"{where}: {column} must be zero or more, not {row[column]}")
    return value


def _count(row: dict[str, str], column: str, where: str) -> int:
    value = _number(row, column, where)
    if not value.is_integer():
        raise BadRecording(f"{where}: {column} must be a whole number, not {row[column]}")
    return int(value)


def load(path: Path) -> Recording:
    lines = path.read_text(encoding="utf-8").splitlines()
    head = [ln[1:].split(":", 1) for ln in lines if ln.startswith("#")]
    meta = {pair[0].strip(): pair[1].strip() for pair in head if len(pair) == 2}
    if missing := [h for h in HEADERS if not meta.get(h)]:
        raise BadRecording(f"{path.name}: the lines at the top must include # {missing[0]}: ...")
    seconds = _number(meta, "window_seconds", path.name)
    if seconds == 0:
        raise BadRecording(f"{path.name}: window_seconds must be above zero")
    if meta["fault_start"] not in ("none", "unknown"):
        _number(meta, "fault_start", path.name)
    if meta["should_end"] not in ("unknown", *OUTCOME_ORDER):
        raise BadRecording(f"{path.name}: should_end must be one of unknown, {', '.join(OUTCOME_ORDER)}")

    first = next((n for n, ln in enumerate(lines) if ln and not ln.startswith("#")), len(lines))
    rows = csv.DictReader(lines[first:])
    if missing := [c for c in COLUMNS if c not in (rows.fieldnames or ())]:
        raise BadRecording(f"{path.name}: the {missing[0]} column is missing")
    windows: list[Window] = []
    for line, row in enumerate(rows, start=first + 2):
        where = f"{path.name}, line {line}"
        index, requests, errors = (_count(row, c, where) for c in ("index", "requests", "errors"))
        p50, p95 = (_number(row, c, where) for c in ("p50_ms", "p95_ms"))
        if index != len(windows):
            raise BadRecording(f"{where}: expected window {len(windows)}, found {row['index']}")
        if row["version"] not in (STABLE_VERSION, RELEASE_VERSION):
            raise BadRecording(
                f"{where}: version must be {STABLE_VERSION} or {RELEASE_VERSION}, not {row['version']!r}"
            )
        if errors > requests:
            raise BadRecording(f"{where}: more errors ({errors}) than requests ({requests})")
        start = index * seconds
        windows.append(Window(index, row["version"], start, start + seconds, requests, errors, p50, p95))
    fields = {h: meta[h] for h in HEADERS if h != "window_seconds"}
    return Recording(name=path.stem, window_seconds=seconds, windows=tuple(windows), **fields)


def save(recording: Recording, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        for header in HEADERS:
            value = getattr(recording, header)
            file.write(f"# {header}: {value:g}\n" if isinstance(value, float) else f"# {header}: {value}\n")
        out = csv.writer(file, lineterminator="\n")
        out.writerow(COLUMNS)
        for w in recording.windows:
            out.writerow([w.index, w.version, w.requests, w.errors, round(w.p50_ms, 2), round(w.p95_ms, 2)])


def _switch_shows_within(cfg: PolicyConfig) -> int:
    """Windows a recorded rollback may take to show up. Requests already sent to v2 can finish until they time out."""
    return math.ceil(cfg.request_timeout_ms / 1000 / cfg.window_seconds) + 1


def replay(recording: Recording, cfg: PolicyConfig | None = None) -> Replay:
    """Thresholds only: the anomaly score learned the simulator's normal, not this service's."""
    cfg = replace(cfg or PolicyConfig(), window_seconds=recording.window_seconds)
    windows = recording.windows
    learned = windows[: cfg.baseline_windows]
    if len(windows) <= cfg.baseline_windows or any(w.version != STABLE_VERSION for w in learned):
        raise BadRecording(
            f"{recording.name}: needs more than {cfg.baseline_windows} windows, and the first "
            f"{cfg.baseline_windows} must be from {STABLE_VERSION}, to learn what normal looks like"
        )
    guardian = Guardian(cfg, compute_baseline(learned))
    decisions = [baseline_decision(w) for w in learned]
    stopped_at = None
    for w in windows[cfg.baseline_windows :]:
        d = guardian.observe(w)
        decisions.append(d)
        if d.action == "rollback":
            after = windows[w.index + 1 : w.index + 1 + _switch_shows_within(cfg)]
            if not any(n.version == STABLE_VERSION for n in after):
                stopped_at = w.index
                break
            guardian.confirm_rollback(d, STABLE_VERSION)
    run = finalize(
        _scenario(recording), 0, "recorded", cfg, guardian.baseline, decisions, _released(recording)
    )
    return Replay(recording, run, stopped_at)


def verdicts(recording: Recording, cfg: PolicyConfig | None = None) -> list[str]:
    """Every window against the limits, also the ones after a replay had to stop."""
    cfg = replace(cfg or PolicyConfig(), window_seconds=recording.window_seconds)
    baseline = compute_baseline(recording.windows[: cfg.baseline_windows])
    return [judge_window(w, baseline, cfg).status for w in recording.windows]


def describe(r: Replay) -> list[str]:
    """What the replay shows and, as important, what it cannot show."""
    s, rollback, lines = r.run.summary, r.rollback, []
    if rollback is None:
        lines.append(f"The guardian did not roll back. Outcome: {s.outcome}.")
    elif r.stopped_at is not None:
        lines.append(
            f"The guardian would have rolled back after window {r.stopped_at}, at {rollback.window.t_end_s:g} s. The "
            "recording stayed on v2, so what would have happened next is not known."
        )
    else:
        lines.append(f"The guardian rolled back at {rollback.window.t_end_s:g} s. Outcome: {s.outcome}.")
    if r.recording.fault_start == "unknown":
        lines.append("When the fault began is not known, so there is no detection delay.")
    elif s.detection_delay_s is not None:
        lines.append(f"That was {s.detection_delay_s:g} s after the fault began.")
    if s.time_to_recovery_s is not None:
        lines.append(f"Recovery was verified {s.time_to_recovery_s:g} s after the rollback.")
    if r.as_expected is None:
        lines.append("The recording does not say how it should have ended.")
    elif not r.as_expected:
        lines.append(f"That is wrong: it should have ended as {r.recording.should_end}.")
    return lines


def _scenario(r: Recording) -> Scenario:
    """A recording described as a scenario, so that it is summarised by the same code as every other run."""
    fault = FaultProfile("none")
    if r.fault_start_s is not None:
        fault = FaultProfile("recorded", start_window=int(r.fault_start_s // r.window_seconds))
    end = "none" if r.should_end == "unknown" else r.should_end
    return Scenario(r.name, r.title, r.about, fault, end, len(r.windows), r.released_window or 0)


def _released(r: Recording) -> list[TimelineEvent]:
    if (at := r.released_window) is None:
        return []
    return [
        TimelineEvent(
            at, at * r.window_seconds, "deployed", "v2 released next to v1", "Traffic now goes to v2."
        )
    ]

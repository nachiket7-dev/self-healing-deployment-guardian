"""Writes docs/RESULTS.md, and the results table in README.md, from real runs.

No number in either is typed by hand: change the policy or the simulator and `python -m app.cli results`
rewrites them. `--check` fails when the files no longer match what the code produces.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from .domain.policy import PolicyConfig
from .recorded import report
from .runner import evaluate_scenario, run_virtual
from .sim.scenarios import SCENARIOS

ROOT = Path(__file__).resolve().parents[2]
SEEDS = 200
SCORED_SEEDS = 20  # the anomaly score takes most of the time, so its table uses fewer runs
BREACH_COUNTS = (1, 2, 3, 5)
BLIP_WINDOWS = (1, 2, 3, 4)
START, END = "<!-- results:start -->", "<!-- results:end -->"
OUTCOME = {
    "none": "no incident",
    "dismissed": "dismissed, no rollback",
    "resolved": "resolved",
    "open": "still open",
    "unresolved": "unresolved, needs a person",
}


@dataclass(frozen=True)
class Results:
    document: str
    readme: str


def _seconds(agg: dict[str, Any]) -> str:
    return "n/a" if agg["mean"] is None else f"{agg['mean']:.1f} ± {agg['sd']:.1f} s"


def _table(head: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join("| " + " | ".join(str(c) for c in line) + " |" for line in lines)


def _and(items: Sequence[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _evaluate(cfg: PolicyConfig, seeds: int, *, scored: bool = False) -> dict[str, dict[str, Any]]:
    return {
        n: evaluate_scenario(s, range(seeds), cfg, use_anomaly=scored) | {"title": s.title}
        for n, s in SCENARIOS.items()
    }


def _exceptions(rows: dict[str, dict[str, Any]], cfg: PolicyConfig, seeds: int) -> str:
    """Name every run that did not end as expected, so nobody has to go looking for it."""
    lines = []
    for name, row in rows.items():
        if row["matches_expected"] == row["seeds"]:
            continue
        ended = {
            s: run_virtual(SCENARIOS[name], s, cfg, use_anomaly=False).summary.outcome for s in range(seeds)
        }
        odd = [f"seed {s} ({OUTCOME[o]})" for s, o in ended.items() if o != row["expected_outcome"]]
        lines.append(f"{row['title']} ended differently in {len(odd)} of {seeds} runs: {_and(odd)}.")
    return "\n".join(lines) or "Every run ended as expected."


def _sensitivity(cfg: PolicyConfig, seeds: int) -> str:
    calm = [n for n, s in SCENARIOS.items() if not s.expects_rollback]
    table, false, delay = [], {}, {}
    for count in sorted({*BREACH_COUNTS, cfg.breach_windows}):
        rows = _evaluate(replace(cfg, breach_windows=count), seeds)
        false[count] = sum(rows[n]["false_rollbacks"] for n in calm)
        delay[count] = rows["hard_fault"]["detection_delay_s"]["mean"]
        table.append(
            [
                f"{count} (default)" if count == cfg.breach_windows else count,
                *(
                    _seconds(rows[n]["detection_delay_s"])
                    for n in ("hard_fault", "slow_burn", "flapping_fault")
                ),
                f"{false[count]} of {len(calm) * seeds}",
            ]
        )
    head = ["Bad windows in a row", "Hard fault detected", "Slow burn detected", "Flapping fault detected"]
    text = _table([*head, "False rollbacks"], table)
    text += (
        f"\n\nFalse rollbacks are counted over the {len(calm)} scenarios that should never roll back. The second "
        f"rule, {cfg.flap_breaches} bad windows of the last {cfg.flap_span}, stays on in every row, so it caps how "
        "late a flapping fault is caught.\n\n"
    )
    safe = min((c for c in false if false[c] == 0), default=None)
    if safe is None or safe != cfg.breach_windows:
        return f"{text}The smallest count here with no false rollback is {safe}, not the default.\n\n{_blips(cfg, seeds)}"
    faster = max((c for c in false if c < safe), default=None)
    if faster is not None:
        text += (
            f"The default of {safe} is the smallest count here with no false rollback. It costs "
            f"{delay[safe] - delay[faster]:.0f} s on the hard fault compared with {faster}. That follows from how long "
            "the simulated blips last, so the next table varies the length.\n\n"
        )
    return text + _blips(cfg, seeds)


def _blips(cfg: PolicyConfig, seeds: int) -> str:
    """Harmless blips of several lengths against several settings: how much patience each one buys."""
    spike = SCENARIOS["transient_spike"]
    counts = sorted({*BREACH_COUNTS, cfg.breach_windows})
    table, longest = [], 0
    for length in BLIP_WINDOWS:
        blip = replace(spike, fault=replace(spike.fault, duration_windows=length))
        rolled_back = {
            c: evaluate_scenario(blip, range(seeds), replace(cfg, breach_windows=c), use_anomaly=False)[
                "rollbacks"
            ]
            for c in counts
        }
        if rolled_back[cfg.breach_windows] == 0:
            longest = length
        size = f"{length} window{'s' * (length > 1)} ({length * cfg.window_seconds:g} s)"
        table.append([size, *(f"{rolled_back[c]} of {seeds}" for c in counts)])
    names = [f"{c} (default)" if c == cfg.breach_windows else str(c) for c in counts]
    return (
        "### How long a harmless blip does each setting ride out?\n\n"
        "The same spike as the transient spike scenario, made longer. Each cell counts the runs that were rolled "
        "back, although v2 would have recovered by itself.\n\n"
        + _table(["Blip lasts", *(f"{n} bad in a row" for n in names)], table)
        + f"\n\nSo {cfg.breach_windows} is **a choice, not an optimum**: it rides out a blip of up to {longest} windows, "
        f"and rolls back on anything longer. Whether {longest * cfg.window_seconds:g} s is enough depends on the "
        "service, and this simulator cannot tell. Its blips also start exactly on a window boundary. A real one can "
        "touch one window more, so the real margin may be smaller."
    )


def _anomaly(cfg: PolicyConfig, seeds: int) -> tuple[str, str]:
    rows = _evaluate(cfg, seeds, scored=True).values()
    table = _table(
        ["Scenario", "First bad window", "First anomaly alert", "False alerts per run"],
        [
            [
                r["title"],
                _seconds(r["first_breach_delay_s"]),
                _seconds(r["anomaly_first_alert_delay_s"]),
                f"{r['anomaly_false_alert_windows']['mean']:.2f}",
            ]
            for r in rows
        ],
    )
    verdicts: dict[str, list[str]] = {"earlier than": [], "at the same time as": [], "later than": []}
    for r in rows:
        limit, score = r["first_breach_delay_s"]["mean"], r["anomaly_first_alert_delay_s"]["mean"]
        if limit is not None and score is not None:
            key = (
                "earlier than" if score < limit else "later than" if score > limit else "at the same time as"
            )
            verdicts[key].append(r["title"].lower())
    timing = "; ".join(f"{k} the thresholds on {_and(v)}" for k, v in verdicts.items() if v)
    noisiest = max(rows, key=lambda r: r["anomaly_false_alert_windows"]["mean"])
    text = (
        f"On average the score first alerts {timing}. It is noisiest on "
        f"{noisiest['title'].lower()}, with {noisiest['anomaly_false_alert_windows']['mean']:.2f} false alerts per run."
    )
    return table, text


def build(cfg: PolicyConfig | None = None) -> Results:
    cfg = cfg or PolicyConfig()
    rows = _evaluate(cfg, SEEDS)
    head = [
        "Scenario",
        "Should end",
        "Ended that way",
        "Rollbacks",
        "Detection delay",
        "Time to verified recovery",
    ]
    table = _table(
        head,
        [
            [
                r["title"],
                OUTCOME[r["expected_outcome"]].capitalize(),
                f"{r['matches_expected']} of {r['seeds']}",
                r["rollbacks"],
                _seconds(r["detection_delay_s"]),
                _seconds(r["time_to_recovery_s"]),
            ]
            for r in rows.values()
        ],
    )
    calm = [rows[n] for n, s in SCENARIOS.items() if not s.expects_rollback]
    calm_runs, false = sum(r["seeds"] for r in calm), sum(r["false_rollbacks"] for r in calm)
    caught = [r for r in rows.values() if r["detection_delay_s"]["mean"] is not None]
    recovered = [r for r in rows.values() if r["time_to_recovery_s"]["mean"] is not None]
    stuck = rows["fault_in_both_versions"]
    listed = lambda rs, key: _and([f"{r['title'].lower()} {_seconds(r[key])}" for r in rs])  # noqa: E731
    bound = (
        f" Even so, with none in {calm_runs} runs the true rate in this simulator could still be up to about "
        f"{1 - 0.05 ** (1 / calm_runs):.1%} (95% confidence)."
        if false == 0
        else ""
    )
    anomaly_table, anomaly_text = _anomaly(cfg, SCORED_SEEDS)
    settings = _table(["Setting", "Value"], [[f"`{k}`", f"{v:g}"] for k, v in asdict(cfg).items()])
    document = f"""<!-- Written by `python -m app.cli results`. Do not edit: CI fails if a number here is changed by hand. -->

# Results

## What these results do not show

- **Almost all of it is simulated.** Only the part "On a real service that was really overloaded" was measured on running services. Everything else comes from this project's own simulator, and shows that the control logic works, not how it would behave in production.
- **The same author chose the faults and the limits.** Most faults are large compared with the limits, so catching them is not hard. That is also why many spreads are 0.0: it is not a sign of precision.
- **Time comes in steps.** Windows last {cfg.window_seconds:g} s, so nothing can be noticed sooner than that.
- **Live mode is not measured here.** It runs the same guardian over real HTTP, with scripted faults and a faster clock.

## How they were made

```bash
cd backend && python -m app.cli results
```

Each scenario ran {SEEDS} times, with seeds 0 to {SEEDS - 1}. The anomaly score table uses seeds 0 to {SCORED_SEEDS - 1}, because scoring is slow. Delays are mean ± standard deviation. The same seed always gives the same run.

<details>
<summary>The policy settings used</summary>

{settings}

</details>

## Every scenario with the default policy

{table}

{_exceptions(rows, cfg, SEEDS)}

## Is the default too slow, or too eager?

{_sensitivity(cfg, SEEDS)}

{report.section(cfg, _table)}

## The anomaly score against the thresholds

The score is advisory and never triggers an action. Both delays count from the start of the fault to the end of the first window that was flagged, so neither includes the wait for a sustained breach.

{anomaly_table}

## What this supports

- **Detects faults quickly.** From the start of the fault to a confirmed breach: {listed(caught, "detection_delay_s")}.
- **Verifies recovery before saying so.** From the rollback to verified recovery: {listed(recovered, "time_to_recovery_s")}. With a fault in both versions, {stuck["outcomes"].get("unresolved", 0)} of {stuck["seeds"]} runs ended unresolved and none was reported as fixed.
- **Does not roll back a healthy release.** {false} false rollbacks in {calm_runs} runs that should not roll back.{bound}
- **The anomaly score is a second opinion.** {anomaly_text}
"""
    headline = (
        f"Over {SEEDS} simulated runs of each scenario: the hard fault was confirmed "
        f"{_seconds(rows['hard_fault']['detection_delay_s'])} after it began and recovery verified "
        f"{_seconds(rows['hard_fault']['time_to_recovery_s'])} after the rollback. There were {false} false rollbacks "
        f"in {calm_runs} runs that should not roll back.\n\n{report.headline(cfg)}"
    )
    if stuck["outcomes"].get("resolved", 0):
        raise RuntimeError(
            "A fault in both versions was reported as resolved. Fix that before writing results."
        )
    return Results(document, f"{headline}\n\n{table}")


def render_files(cfg: PolicyConfig | None = None) -> dict[Path, str]:
    """What each file should contain."""
    built = build(cfg)
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise SystemExit(f"README.md needs the lines {START} and {END} around its results table.")
    before, after = text.split(START)[0], text.split(END)[1]
    return {
        ROOT / "docs" / "RESULTS.md": built.document,
        readme: f"{before}{START}\n{built.readme}\n{END}{after}",
    }


def write(*, check: bool = False) -> None:
    files = render_files()
    stale = [
        str(p.relative_to(ROOT))
        for p, text in files.items()
        if not p.exists() or p.read_text(encoding="utf-8") != text
    ]
    if check:
        if stale:
            raise SystemExit(
                f"Out of date: {_and(stale)}. Run `python -m app.cli results` and commit the change."
            )
        print("docs/RESULTS.md and README.md match what the code produces.")
        return
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
    print(f"Changed: {_and(stale)}." if stale else "Nothing changed.")

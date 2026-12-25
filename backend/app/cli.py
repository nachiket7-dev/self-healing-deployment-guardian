"""Command line tools.

python -m app.cli demo                       # run every scenario (virtual time) into the local DB
python -m app.cli demo --reset               # the same, but delete every saved run first
python -m app.cli evaluate --seeds 20        # N-seed table: detection delay, recovery, false rollbacks
python -m app.cli evaluate --check           # the same, and fail if any run ended wrong (used in CI)
python -m app.cli results                    # write docs/RESULTS.md and the README table from real runs
python -m app.cli live --scenario hard_fault # the same scenario over real HTTP, saved when it ends
python -m app.cli record overload            # record a real service in its own processes (about 2 minutes)
python -m app.cli replay recordings/overload.csv # feed a recording to the guardian, window by window
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from . import results as results_doc
from .config import Settings
from .db import Database
from .domain.guardian import Decision
from .domain.policy import PolicyConfig
from .live.harness import run_live
from .recorded.record import PLANS, record
from .recorded.replay import RECORDINGS, BadRecording, describe, load, replay, save
from .runner import evaluate_scenario, run_virtual
from .schemas import MAX_SEED
from .services import reset, save_run
from .sim.scenarios import SCENARIOS, get_scenario


def _seed(text: str) -> int:
    if not text.isdecimal() or int(text) > MAX_SEED:
        raise argparse.ArgumentTypeError(f"the seed must be a whole number from 0 to {MAX_SEED}")
    return int(text)


def _fmt(agg: dict) -> str:
    return "n/a" if agg["mean"] is None else f"{agg['mean']:.1f} ± {agg['sd']:.1f} s (n={agg['n']})"


def demo(args: argparse.Namespace) -> None:
    db = Database(Settings.from_env().database_url)
    with db.session() as session:
        if args.reset:
            reset(session)
        for name, scenario in SCENARIOS.items():
            row = save_run(session, run_virtual(scenario, args.seed))
            print(f"{name:24} -> {row.outcome}")
    print("Saved. Start the API and open the dashboard.")


def evaluate(args: argparse.Namespace) -> None:
    cfg = PolicyConfig()
    print(f"Sandbox demo service, {args.seeds} seeded runs per scenario, {cfg.window_seconds:g} s windows.\n")
    print(
        f"{'scenario':<26}{'outcome as expected':>20}{'rollbacks':>11}{'false':>7}  {'detection delay':<26}{'time to recovery':<26}"
    )
    wrong: list[str] = []
    for scenario in SCENARIOS.values():
        r = evaluate_scenario(
            scenario, range(args.seeds), use_anomaly=False
        )  # the table has no anomaly column
        if r["matches_expected"] < r["seeds"] or r["false_rollbacks"]:
            wrong.append(f"{scenario.name}: expected {scenario.expected_outcome}, got {r['outcomes']}")
        print(
            f"{r['scenario']:<26}{r['matches_expected']:>15}/{r['seeds']:<4}{r['rollbacks']:>11}{r['false_rollbacks']:>7}"
            f"  {_fmt(r['detection_delay_s']):<26}{_fmt(r['time_to_recovery_s']):<26}"
        )

    if args.check and wrong:
        sys.exit("\nThese scenarios did not all end as expected:\n  " + "\n  ".join(wrong))


def results(args: argparse.Namespace) -> None:
    results_doc.write(check=args.check)


def live(args: argparse.Namespace) -> None:
    scenario = get_scenario(args.scenario)
    result = asyncio.run(run_live(scenario, args.seed, time_scale=args.time_scale, rps=args.rps))
    db = Database(Settings.from_env().database_url)
    with db.session() as session:
        row = save_run(session, result)
    s = result.summary
    print(
        f"Live run saved as run {row.id}: outcome={s.outcome}, rolled_back={s.rolled_back}, detection delay={s.detection_delay_s}"
    )


def _print_window(d: Decision) -> None:
    w = d.window
    print(
        f"{w.index:>4}  {w.version}  {w.requests:>5} requests  {w.errors:>4} failed  p95 {w.p95_ms:>6.0f} ms"
        f"  {d.verdict.status:<8} {d.state_after.value}{'  <- rollback' if d.action == 'rollback' else ''}"
    )


def record_service(args: argparse.Namespace) -> None:
    for name in PLANS if args.name == "all" else [args.name]:
        plan = PLANS[name]
        print(f"\n{plan.title}: {plan.about}")
        recording, _ = asyncio.run(record(plan, on_window=_print_window))
        path = args.out / f"{name}.csv"
        save(recording, path)
        print(f"Saved {path}")


def replay_file(args: argparse.Namespace) -> None:
    try:
        result = replay(load(args.file))
    except (OSError, UnicodeDecodeError, BadRecording) as err:
        sys.exit(f"Cannot replay it. {err}")
    r = result.recording
    print(f"{r.title}: {r.about}\nRecorded {r.made}. {len(r.windows)} windows of {r.window_seconds:g} s.\n")
    for d in result.run.decisions:
        _print_window(d)
    print("\n" + "\n".join(describe(result)))


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("demo", help="run every scenario in virtual time and save the results")
    p.add_argument("--seed", type=_seed, default=42)
    p.add_argument("--reset", action="store_true", help="delete every saved run first, live runs included")
    p.set_defaults(func=demo)
    p = sub.add_parser("evaluate", help="N-seed evaluation table")
    p.add_argument("--seeds", type=int, default=20)
    p.add_argument("--check", action="store_true", help="exit with an error if any run ended wrong")
    p.set_defaults(func=evaluate)
    p = sub.add_parser("results", help="write docs/RESULTS.md and the README results table")
    p.add_argument("--check", action="store_true", help="change nothing, fail if either is out of date")
    p.set_defaults(func=results)
    p = sub.add_parser("live", help="run a scenario over real HTTP (in-process) and save it")
    p.add_argument("--scenario", default="hard_fault", choices=list(SCENARIOS))
    p.add_argument("--seed", type=_seed, default=42)
    p.add_argument("--time-scale", type=float, default=0.2, help="0.2 makes a 5 s window last 1 s")
    p.add_argument("--rps", type=float, default=100.0)
    p.set_defaults(func=live)
    p = sub.add_parser("record", help="record a release of the real service to a CSV file")
    p.add_argument("name", choices=[*PLANS, "all"])
    p.add_argument("--out", type=Path, default=RECORDINGS, help="folder for the file")
    p.set_defaults(func=record_service)
    p = sub.add_parser("replay", help="feed a recording to the guardian")
    p.add_argument("file", type=Path)
    p.set_defaults(func=replay_file)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

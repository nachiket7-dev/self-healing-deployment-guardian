"""Command line tools.

python -m app.cli demo                       # run every scenario (virtual time) into the local DB
python -m app.cli evaluate --seeds 20        # N-seed table: detection delay, recovery, false rollbacks
python -m app.cli live --scenario hard_fault # the same scenario over real HTTP, saved to the DB
"""

from __future__ import annotations

import argparse
import asyncio

from .config import Settings
from .db import Database
from .domain.policy import PolicyConfig
from .live.harness import run_live
from .runner import evaluate_scenario, run_virtual
from .services import reset, save_run
from .sim.scenarios import SCENARIOS, get_scenario


def _fmt(agg: dict) -> str:
    return "n/a" if agg["mean"] is None else f"{agg['mean']:.1f} ± {agg['sd']:.1f} s (n={agg['n']})"


def demo(args: argparse.Namespace) -> None:
    db = Database(Settings.from_env().database_url)
    with db.session() as session:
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
    for scenario in SCENARIOS.values():
        r = evaluate_scenario(scenario, range(args.seeds))
        print(
            f"{r['scenario']:<26}{r['matches_expected']:>15}/{r['seeds']:<4}{r['rollbacks']:>11}{r['false_rollbacks']:>7}"
            f"  {_fmt(r['detection_delay_s']):<26}{_fmt(r['time_to_recovery_s']):<26}"
        )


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


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("demo", help="run every scenario in virtual time and save the results")
    p.add_argument("--seed", type=int, default=42)
    p.set_defaults(func=demo)
    p = sub.add_parser("evaluate", help="N-seed evaluation table")
    p.add_argument("--seeds", type=int, default=20)
    p.set_defaults(func=evaluate)
    p = sub.add_parser("live", help="run a scenario over real HTTP (in-process) and save it")
    p.add_argument("--scenario", default="hard_fault", choices=list(SCENARIOS))
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--time-scale", type=float, default=0.2, help="0.2 makes a 5 s window last 1 s")
    p.add_argument("--rps", type=float, default=100.0)
    p.set_defaults(func=live)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

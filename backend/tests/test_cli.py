"""The command line tools: what they keep, what they reject, and when they fail."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app import cli
from app.db import Database
from app.services import list_runs


@pytest.fixture()
def run_cli(monkeypatch, tmp_path):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("GUARDIAN_DATABASE_URL", url)

    def run(*args: str) -> int:
        """Run a command and return how many runs are saved afterwards."""
        monkeypatch.setattr("sys.argv", ["app.cli", *args])
        cli.main()
        with Database(url).session() as session:
            return len(list_runs(session))

    return run


def test_demo_keeps_earlier_runs_unless_asked_to_reset(run_cli):
    once = run_cli("demo")
    assert once == len(cli.SCENARIOS)
    assert run_cli("demo") == 2 * once
    assert run_cli("demo", "--reset") == once


@pytest.mark.parametrize("seed", ["-1", "1.5", "nope", str(2**70)])
def test_an_invalid_seed_is_refused_with_a_message(run_cli, capsys, seed):
    with pytest.raises(SystemExit) as stop:
        run_cli("demo", f"--seed={seed}")
    assert stop.value.code == 2 and "whole number from 0" in capsys.readouterr().err


def test_evaluate_check_passes_when_every_run_ends_as_expected(run_cli):
    run_cli("evaluate", "--seeds", "3", "--check")


def test_evaluate_check_fails_when_a_scenario_ends_wrong(run_cli, monkeypatch):
    wrong = replace(cli.SCENARIOS["hard_fault"], expected_outcome="none")
    monkeypatch.setitem(cli.SCENARIOS, "hard_fault", wrong)
    run_cli("evaluate", "--seeds", "3")  # without --check it only reports
    with pytest.raises(SystemExit) as stop:
        run_cli("evaluate", "--seeds", "3", "--check")
    assert "hard_fault" in str(stop.value.code)  # exiting with a message prints it and returns status 1

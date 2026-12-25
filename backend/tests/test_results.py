"""The results document: limits first, every number from a run, and a check that notices a stale file."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app import cli, results
from app.domain.policy import PolicyConfig


@pytest.fixture()
def repo(tmp_path, monkeypatch):
    """A stand-in repository, and few seeds so the test is quick."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "README.md").write_text(f"Intro\n\n{results.START}\nold table\n{results.END}\n\nOutro\n")
    monkeypatch.setattr(results, "ROOT", tmp_path)
    monkeypatch.setattr(results, "SEEDS", 2)
    monkeypatch.setattr(results, "SCORED_SEEDS", 1)
    return tmp_path


def run(monkeypatch, *args: str) -> None:
    monkeypatch.setattr("sys.argv", ["app.cli", "results", *args])
    cli.main()


def test_the_limits_come_before_any_result(repo):
    document = results.build().document
    assert document.index("## What these results do not show") < document.index("|")
    assert "simulat" in document.lower() and "root cause" not in document.lower()


def test_the_numbers_come_from_the_runs(repo):
    default, slower = results.build(), results.build(replace(PolicyConfig(), breach_windows=4))
    for old, new in ((default.document, slower.document), (default.readme, slower.readme)):
        hard_fault = lambda text: next(ln for ln in text.splitlines() if ln.startswith("| Hard fault"))  # noqa: E731
        assert "15.0 ± 0.0 s" in hard_fault(old) and "20.0 ± 0.0 s" in hard_fault(new)


def test_a_run_that_ended_differently_is_named(repo, monkeypatch):
    monkeypatch.setattr(results, "SEEDS", 73)  # seed 72 is the known one-window blip
    assert "seed 72 (dismissed, no rollback)" in results.build().document


def test_the_default_is_shown_as_a_trade_off_not_as_proven(repo):
    text = results.build().document
    section = text[
        text.index("## Is the default too slow, or too eager?") : text.index("## The anomaly score")
    ]
    blips = [ln.split("|")[1:-1] for ln in section.splitlines() if " windows (" in ln or " window (" in ln]
    rolled_back = {row[0].split()[0]: [c.strip() for c in row[1:]] for row in blips}
    # Columns are 1, 2, 3 and 5 bad windows in a row. A setting rides out blips shorter than itself, and only those.
    assert rolled_back["1"] == ["2 of 2", "0 of 2", "0 of 2", "0 of 2"]
    assert rolled_back["2"] == ["2 of 2", "2 of 2", "0 of 2", "0 of 2"]
    assert rolled_back["3"] == ["2 of 2", "2 of 2", "2 of 2", "0 of 2"]
    assert "rides out a blip of up to 2 windows" in section and "a choice" in section


def test_writing_fills_both_files_and_keeps_the_rest_of_the_readme(repo, monkeypatch):
    run(monkeypatch)
    readme = (repo / "README.md").read_text()
    assert readme.startswith("Intro\n") and readme.endswith("Outro\n") and "old table" not in readme
    assert "| Hard fault" in readme and (repo / "docs" / "RESULTS.md").exists()
    run(monkeypatch, "--check")


@pytest.mark.parametrize("name", ["README.md", "docs/RESULTS.md"])
def test_check_fails_when_a_number_was_changed_by_hand(repo, monkeypatch, name):
    run(monkeypatch)
    path = repo / name
    path.write_text(path.read_text().replace("15.0 ± 0.0 s", "9.0 ± 0.0 s", 1))
    before = path.read_text()
    with pytest.raises(SystemExit) as stop:
        run(monkeypatch, "--check")
    assert name in str(stop.value.code) and path.read_text() == before

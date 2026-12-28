"""Live runs started through the API: progress while they run, one at a time, and an honest end."""

from __future__ import annotations

import multiprocessing
import os
import signal
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.api.serializers import run_detail
from app.config import Settings
from app.db import Database
from app.main import create_app
from app.runner import finalize, run_events, run_virtual
from app.services import end_run, get_run, save_progress, start_run
from app.sim.scenarios import SCENARIOS


@pytest.fixture()
def settings(tmp_path) -> Settings:
    return Settings(database_url=f"sqlite:///{tmp_path / 'live.db'}", live_time_scale=0.1)


def start(client, scenario="hard_fault"):
    return client.post("/api/runs", json={"scenario": scenario, "seed": 42, "mode": "live"})


def poll(client, run_id: int, done, seconds: float = 40) -> list[dict]:
    """Read the run until `done(run)`, and return every version seen on the way."""
    seen, end = [], time.monotonic() + seconds
    while time.monotonic() < end:
        run = client.get(f"/api/runs/{run_id}").json()
        if not seen or run != seen[-1]:
            seen.append(run)
        if done(run):
            return seen
        time.sleep(0.05)
    raise AssertionError(f"still {seen[-1]['status']} with {len(seen[-1]['windows'])} windows")


def kill_worker() -> None:
    (worker,) = multiprocessing.active_children()
    os.kill(worker.pid, signal.SIGKILL)


def test_a_live_run_fills_in_window_by_window_and_ends_verified(settings):
    with TestClient(create_app(settings)) as client:
        res = start(client)
        assert res.status_code == 202
        run = res.json()
        assert (run["status"], run["windows"], run["baseline"]) == ("running", [], None)
        assert run["matches_expected"] is None and run["total_windows"] == 30 and run["time_scale"] == 0.1

        second = start(client, "healthy")
        assert second.status_code == 409 and f"run {run['id']}" in second.json()["detail"]
        assert client.post("/api/reset").status_code == 409  # it would delete the run being written
        assert (
            client.post("/api/runs", json={"scenario": "healthy"}).status_code == 200
        )  # simulated ones still work

        seen = poll(client, run["id"], lambda r: r["status"] != "running")
        counts = [len(r["windows"]) for r in seen]
        assert counts == sorted(counts) and len(set(counts)) > 20  # it grew as windows arrived
        for r in seen:  # nothing is shown before it happened, and no verdict is given early
            reached = len(r["windows"])
            assert all(e["window_index"] < max(reached, 1) for e in r["events"])
            assert (r["matches_expected"] is None) == (r["status"] == "running")
        final = seen[-1]
        assert (final["status"], final["outcome"], final["matches_expected"]) == (
            "finished",
            "resolved",
            True,
        )
        assert len(final["windows"]) == 30 and final["incidents"][0]["rolled_back"] is True
        assert final["windows"][3]["anomaly_score"] is None  # the baseline is not scored
        assert all(w["anomaly_score"] is not None for w in final["windows"][4:])

        again = start(client, "healthy")  # the next one may start now
        assert again.status_code == 202
    with TestClient(create_app(settings)) as client:  # the backend stopped while it ran
        cut_off = client.get(f"/api/runs/{again.json()['id']}").json()
        assert (cut_off["status"], cut_off["matches_expected"]) == ("interrupted", None)


@pytest.mark.parametrize("first", range(4))  # so that each window arrives before each of the steps once
def test_a_window_that_arrives_while_a_run_is_read_brings_no_event_too_early(settings, first):
    """A run is read in several steps, and here a live one grows before each of them."""
    db, scenario = Database(settings.database_url), SCENARIOS["hard_fault"]
    whole = run_virtual(scenario, 42, use_anomaly=False)
    known = run_events(scenario, whole.cfg)
    with db.session() as session:
        run_id = start_run(session, scenario, 42, whole.cfg, 1.0).id
    arriving, saving = iter(range(1 + first, 31)), False

    def arrive(*_) -> None:
        nonlocal saving
        if not saving and (n := next(arriving, None)):
            saving = True
            with db.session() as other:
                so_far = finalize(scenario, 42, "live", whole.cfg, whole.baseline, whole.decisions[:n], known)
                save_progress(other, run_id, so_far)
            saving = False

    event.listen(db.engine, "before_cursor_execute", arrive)
    windows = 0
    while windows < 30:
        with db.session() as session:
            run = run_detail(get_run(session, run_id))
        windows = len(run.windows)
        assert [e.kind for e in run.events if e.window_index >= windows] == []


def test_a_run_left_over_from_a_crash_is_marked_interrupted_on_the_next_start(settings):
    app = create_app(settings)
    client = TestClient(app)  # no context manager: the app never gets to shut down properly
    run_id = start(client).json()["id"]
    poll(client, run_id, lambda r: len(r["windows"]) >= 2)
    kill_worker()
    poll(client, run_id, lambda r: r["status"] == "failed")
    with app.state.db.session() as session:
        end_run(session, run_id, "running", None)  # as it stays when the whole backend is killed
    with TestClient(create_app(settings)) as after:
        run = after.get(f"/api/runs/{run_id}").json()
        assert run["status"] == "interrupted" and len(run["windows"]) >= 2  # what was measured is kept


def test_a_live_run_whose_process_dies_is_failed_not_finished(settings):
    with TestClient(create_app(settings)) as client:
        run_id = start(client).json()["id"]
        poll(client, run_id, lambda r: len(r["windows"]) >= 1)
        kill_worker()
        run = poll(client, run_id, lambda r: r["status"] != "running", seconds=10)[-1]
        assert run["status"] == "failed" and "stopped unexpectedly" in run["error"]
        assert run["matches_expected"] is None
        assert start(client).status_code == 202  # and it does not block the next one


def test_a_simulated_run_is_finished_at_normal_speed(client):
    run = client.post("/api/runs", json={"scenario": "hard_fault"}).json()
    assert (run["status"], run["time_scale"], run["error"]) == ("finished", 1.0, None)
    assert client.post("/api/runs", json={"scenario": "nope", "mode": "live"}).status_code == 404

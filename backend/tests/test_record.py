"""Recording a real service: separate processes, real work, real overload. Short windows, or it takes minutes."""

from __future__ import annotations

import asyncio
from dataclasses import replace

import httpx
import pytest

from app.domain.policy import PolicyConfig
from app.recorded.processes import KEEP_ALIVE_S, client, running
from app.recorded.record import PLANS, record
from app.recorded.replay import load, replay, save

QUICK = replace(PolicyConfig(), window_seconds=1.0)
BUSY = (30.0,) * 5 + (120.0,) * 13


def test_overload_is_rolled_back_and_the_recording_repeats_it(tmp_path):
    plan = replace(PLANS["overload"], rates=BUSY)
    recording, decisions = asyncio.run(record(plan, QUICK))
    save(recording, tmp_path / "overload.csv")
    again = replay(load(tmp_path / "overload.csv"))
    assert any(d.action == "rollback" for d in decisions)
    assert recording.windows[-1].version == "v1"
    assert [d.state_after for d in again.run.decisions] == [d.state_after for d in decisions]
    assert again.outcome == "resolved"
    assert again.run.summary.detection_delay_s is None  # nobody knows when it began


def test_the_same_traffic_on_a_healthy_release_changes_nothing():
    plan = replace(PLANS["healthy_release"], rates=BUSY[:12])
    recording, decisions = asyncio.run(record(plan, QUICK))
    assert not any(d.action == "rollback" for d in decisions)
    assert recording.windows[-1].version == "v2"
    assert sum(w.errors for w in recording.windows) == 0


def test_servers_keep_idle_connections_longer_than_clients_do():
    """Or a window read every 5 s can hit a connection the server is just closing."""
    pool = client("http://127.0.0.1:1")._transport._pool
    assert KEEP_ALIVE_S > pool._keepalive_expiry


def test_the_processes_are_gone_afterwards_and_the_router_stays_in_the_sandbox():
    with running("service") as v1, running("router", "--v1", v1, "--v2", v1, "--timeout-ms", "500") as router:
        assert httpx.put(f"{router}/admin/route", json={"version": "prod"}).status_code == 403
        assert httpx.get(f"{router}/work", params={"rid": 1}).status_code == 200
        assert router.startswith("http://127.0.0.1:") and router != v1
    for url in (v1, router):
        with pytest.raises(httpx.TransportError):
            httpx.get(f"{url}/health")

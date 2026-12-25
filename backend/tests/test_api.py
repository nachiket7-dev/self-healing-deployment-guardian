import pytest


def test_run_a_scenario_and_read_its_timeline(client):
    res = client.post("/api/runs", json={"scenario": "hard_fault", "seed": 42})
    assert res.status_code == 200
    run = res.json()
    assert run["outcome"] == "resolved" and run["matches_expected"] is True
    assert len(run["windows"]) == 30 and run["incidents"][0]["rolled_back"] is True
    kinds = [e["kind"] for e in run["events"]]
    assert kinds[-1] == "resolved" and "rollback_decided" in kinds
    assert client.get(f"/api/runs/{run['id']}").json()["id"] == run["id"]


def test_unresolved_incident_is_labelled_unresolved(client):
    run = client.post("/api/runs", json={"scenario": "fault_in_both_versions", "seed": 1}).json()
    assert run["outcome"] == "unresolved"
    assert run["incidents"][0]["outcome"] == "unresolved"
    assert "resolved" not in [e["kind"] for e in run["events"]]


def test_incidents_list_links_back_to_runs(client):
    client.post("/api/runs", json={"scenario": "hard_fault"})
    client.post("/api/runs", json={"scenario": "healthy"})
    items = client.get("/api/incidents").json()
    assert len(items) == 1 and items[0]["scenario"] == "hard_fault"


def test_evaluate_returns_mean_and_spread_per_scenario(client):
    body = client.post("/api/evaluate", json={"seeds": 10, "anomaly": False}).json()
    rows = {r["scenario"]: r for r in body["rows"]}
    assert rows["healthy"]["false_rollbacks"] == 0
    assert rows["hard_fault"]["detection_delay_s"]["n"] == 10
    assert set(rows["hard_fault"]["detection_delay_s"]) == {"n", "mean", "sd"}


def test_anomaly_can_be_switched_off_and_decisions_do_not_change(client):
    on = client.post("/api/runs", json={"scenario": "hard_fault", "seed": 3, "anomaly": True}).json()
    off = client.post("/api/runs", json={"scenario": "hard_fault", "seed": 3, "anomaly": False}).json()
    assert all(w["anomaly_score"] is None for w in off["windows"])
    assert any(w["anomaly_score"] is not None for w in on["windows"])
    assert [(w["action"], w["state_after"]) for w in on["windows"]] == [
        (w["action"], w["state_after"]) for w in off["windows"]
    ]


def test_unknown_scenario_and_run_are_404(client):
    assert client.post("/api/runs", json={"scenario": "nope"}).status_code == 404
    assert client.get("/api/runs/999").status_code == 404


@pytest.mark.parametrize("seed", [-1, 1.5, 2**70])
def test_an_invalid_seed_is_refused_not_a_crash(client, seed):
    res = client.post("/api/runs", json={"scenario": "healthy", "seed": seed})
    assert res.status_code == 422 and res.json()["detail"][0]["loc"][-1] == "seed"


def test_reset_clears_everything(client):
    client.post("/api/runs", json={"scenario": "healthy"})
    client.post("/api/reset")
    assert client.get("/api/runs").json() == []


def test_config_exposes_the_policy_numbers(client):
    cfg = client.get("/api/config").json()
    assert cfg["breach_windows"] == 3 and cfg["verify_windows"] == 3

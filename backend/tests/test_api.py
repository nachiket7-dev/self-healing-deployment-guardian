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


def test_the_default_settings_give_exactly_the_default_table(client):
    plain = client.post("/api/evaluate", json={"seeds": 5, "anomaly": False}).json()
    defaults = {s["name"]: s["default"] for s in client.get("/api/config/tunable").json()}
    assert (
        client.post("/api/evaluate", json={"seeds": 5, "anomaly": False, "config": defaults}).json() == plain
    )
    assert client.post("/api/evaluate", json={"seeds": 5, "anomaly": False, "config": {}}).json() == plain


def test_a_custom_setting_changes_the_table_and_is_reported_back(client):
    body = {"seeds": 5, "anomaly": False, "scenarios": ["hard_fault", "longer_blip"]}
    out = client.post("/api/evaluate", json=body | {"config": {"breach_windows": 2}}).json()
    fault, blip = out["rows"]
    assert fault["detection_delay_s"]["mean"] == 10.0  # 15 s with the default of 3
    assert blip["false_rollbacks"] == 5  # none with the default
    assert out["config"]["breach_windows"] == 2 and out["config"]["verify_windows"] == 3
    assert client.get("/api/config").json()["breach_windows"] == 3  # the guardian's own policy is untouched


@pytest.mark.parametrize(
    ("config", "field"),
    [
        ({"breach_windows": 0}, "breach_windows"),
        ({"breach_windows": 11}, "breach_windows"),
        ({"breach_windows": 2.5}, "breach_windows"),
        ({"breach_windows": None}, "breach_windows"),
        ({"flap_breaches": 11}, "flap_breaches"),  # more than the 10 windows it looks back over
        ({"error_rate_limit": 0}, "error_rate_limit"),
        ({"error_rate_limit": 5}, "error_rate_limit"),
        ({"latency_multiple": "fast"}, "latency_multiple"),
        ({"window_seconds": 1}, "window_seconds"),  # part of the simulated world, not a rule
        ({"nonsense": 1}, "nonsense"),
    ],
)
def test_a_bad_setting_is_refused_by_name(client, config, field):
    res = client.post("/api/evaluate", json={"seeds": 1, "config": config})
    assert res.status_code == 422 and res.json()["detail"][0]["loc"][-1] == field


def test_the_limits_offered_are_the_limits_enforced(client):
    for s in client.get("/api/config/tunable").json():
        assert s["min"] <= s["default"] <= s["max"]
        for value, status in ((s["min"], 200), (s["max"], 200), (s["min"] - 1, 422), (s["max"] + 1, 422)):
            body = {"seeds": 1, "anomaly": False, "scenarios": ["healthy"], "config": {s["name"]: value}}
            assert client.post("/api/evaluate", json=body).status_code == status, (s["name"], value)

"""Writes frontend/src/lib/mock-data.json from the real backend, so mock mode matches the API.

    cd backend && PYTHONPATH=. python ../scripts/export_mock_data.py

Takes about a minute, because it runs two scenarios live. `--keep-live` keeps the stored live runs.
"""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["GUARDIAN_DATABASE_URL"] = "sqlite://"  # never the real database

from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "frontend" / "src" / "lib" / "mock-data.json"
LIVE = ("hard_fault", "fault_in_both_versions")  # what mock mode can play back live


def stored() -> dict:
    client = TestClient(create_app(Settings(database_url="sqlite://")))
    get = lambda path: client.get(f"/api{path}").json()  # noqa: E731
    post = lambda path, body: client.post(f"/api{path}", json=body).json()  # noqa: E731
    scenarios = get("/scenarios")
    return {
        "scenarios": scenarios,
        "runs": {s["name"]: post("/runs", {"scenario": s["name"], "seed": 42}) for s in scenarios},
        "evaluation": post("/evaluate", {"seeds": 20}),
        "tunable": get("/config/tunable"),
        # The tuning page: the default settings, with 1 to 5 bad windows in a row.
        "tuning": {
            n: post("/evaluate", {"seeds": 20, "anomaly": False, "config": {"breach_windows": n}}) for n in range(1, 6)
        },
    }


def live() -> dict:
    """Real live runs, made through the same API the browser uses."""
    runs = {}
    with tempfile.TemporaryDirectory() as folder:
        with TestClient(create_app(Settings(database_url=f"sqlite:///{folder}/live.db"))) as client:
            for name in LIVE:
                run = client.post("/api/runs", json={"scenario": name, "seed": 42, "mode": "live"}).json()
                while run["status"] == "running":
                    time.sleep(1)
                    run = client.get(f"/api/runs/{run['id']}").json()
                if not run["matches_expected"]:
                    raise SystemExit(f"The live run of {name} ended {run['outcome']} ({run['status']}). Try again.")
                runs[name] = run
    return runs


if __name__ == "__main__":  # a live run's own process imports this file again, and must not start over
    kept = json.loads(OUT.read_text())["live"] if "--keep-live" in sys.argv else live()
    OUT.write_text(json.dumps(stored() | {"live": kept}, separators=(",", ":")))
    print(f"Wrote {OUT} ({OUT.stat().st_size // 1024} KB)")

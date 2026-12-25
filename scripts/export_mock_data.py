"""Writes frontend/src/lib/mock-data.json from the real backend, so mock mode matches the API.

    cd backend && PYTHONPATH=. python ../scripts/export_mock_data.py
"""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

OUT = Path(__file__).resolve().parent.parent / "frontend" / "src" / "lib" / "mock-data.json"

client = TestClient(create_app(Settings(database_url="sqlite://")))
scenarios = client.get("/api/scenarios").json()
runs = {s["name"]: client.post("/api/runs", json={"scenario": s["name"], "seed": 42}).json() for s in scenarios}
evaluation = client.post("/api/evaluate", json={"seeds": 20}).json()
tunable = client.get("/api/config/tunable").json()
# The tuning page in mock mode: the default settings, with 1 to 5 bad windows in a row.
tuning = {
    n: client.post("/api/evaluate", json={"seeds": 20, "anomaly": False, "config": {"breach_windows": n}}).json()
    for n in range(1, 6)
}
data = {"scenarios": scenarios, "runs": runs, "evaluation": evaluation, "tunable": tunable, "tuning": tuning}
OUT.write_text(json.dumps(data, separators=(",", ":")))
print(f"Wrote {OUT} ({OUT.stat().st_size // 1024} KB)")

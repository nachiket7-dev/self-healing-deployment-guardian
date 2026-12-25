from __future__ import annotations

import os

os.environ["GUARDIAN_DATABASE_URL"] = "sqlite://"  # importing the app must never open the real database

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.policy import Baseline, PolicyConfig, Window
from app.main import create_app


@pytest.fixture()
def client():
    with TestClient(create_app(Settings(database_url="sqlite://"))) as c:
        yield c


@pytest.fixture()
def cfg() -> PolicyConfig:
    return PolicyConfig()


@pytest.fixture()
def baseline() -> Baseline:
    return Baseline(p95_ms=150.0, error_rate=0.004)


def make_window(index: int, code: str = "G", version: str = "v2") -> Window:
    """G = healthy, B = breaching (10% errors, slow), N = too few requests to judge."""
    spec = {"G": (100, 0, 150.0), "B": (100, 10, 900.0), "N": (5, 0, 150.0)}[code]
    requests, errors, p95 = spec
    return Window(index, version, index * 5.0, index * 5.0 + 5.0, requests, errors, 90.0, p95)

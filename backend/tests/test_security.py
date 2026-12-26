"""Another website must not be able to change anything, whatever the user's browser sends for it."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

CHANGES = [
    (method.upper(), path)
    for path, methods in create_app(Settings(database_url="sqlite://")).openapi()["paths"].items()
    for method in methods
    if method not in ("get", "head", "options")
]


def runs(client) -> int:
    return client.get("/api/health").json()["runs"]


def test_there_are_changing_calls_to_check():
    assert ("POST", "/api/reset") in CHANGES and ("POST", "/api/runs") in CHANGES


@pytest.mark.parametrize("method, path", CHANGES)
@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://localhost.evil.example"])
def test_no_changing_call_obeys_another_website(client, method, path, origin):
    assert client.request(method, path, headers={"Origin": origin}).status_code == 403


def test_another_website_cannot_delete_the_saved_runs(client):
    client.post("/api/runs", json={"scenario": "healthy"})
    assert client.post("/api/reset", headers={"Origin": "https://evil.example"}).status_code == 403
    assert runs(client) == 1


@pytest.mark.parametrize("origin", [None, "http://localhost:5173", "http://127.0.0.1:5173"])
def test_our_own_pages_and_programs_still_can(client, origin):
    client.post("/api/runs", json={"scenario": "healthy"})
    assert client.post("/api/reset", headers={"Origin": origin} if origin else {}).status_code == 200
    assert runs(client) == 0


@pytest.mark.parametrize(
    "server, origin, allowed",
    [
        ("http://127.0.0.1:8000", "http://localhost:5174", True),  # 5173 was taken
        ("http://localhost:8000", "http://localhost:8000", True),  # the page at /docs
        ("https://guardian.example", "http://localhost:5174", False),  # a public server
        ("http://evil.example:8000", "http://evil.example:8000", False),  # a name made to point here
    ],
)
def test_a_page_on_this_computer_is_only_trusted_by_a_server_on_this_computer(server, origin, allowed):
    with TestClient(create_app(Settings(database_url="sqlite://")), base_url=server) as client:
        res = client.post("/api/reset", headers={"Origin": origin})
        assert res.status_code == (200 if allowed else 403)


def test_reading_stays_open(client):
    assert client.get("/api/runs", headers={"Origin": "https://evil.example"}).status_code == 200

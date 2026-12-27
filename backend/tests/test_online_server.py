"""The server that is on the internet: who may do what, and what it never gives away."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.domain.policy import ReleaseConfig
from app.online.catalog import APPS, App, load
from app.online.server import OnlineSettings, asker, create_app, slots_for
from app.online.slots import IMAGE, HostError, Slots
from app.online.store import Memory
from tests.online import FAST, SHOP, STEPS, FakeModel, FakeSlots

KEY = {"X-Guardian-Key": "test-key"}
SETTINGS = OnlineSettings(
    key="test-key",
    render_key="render-key",
    page="https://pages.test/guardian/",
    cors_origins=("https://pages.test", "https://guardian.test"),
    ai_token="ai-token",
    database="postgresql://me:db-password@127.0.0.1:1/name",
)
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def server():
    slots = FakeSlots()
    parts = {"slots": slots, "web": slots.web(), "model": FakeModel(), "store": Memory()}
    app = create_app(SETTINGS, **parts, cfg=FAST, steps=STEPS)
    with TestClient(app, base_url="https://guardian.test") as client:
        yield client


def begin(client, version) -> int:
    started = client.post("/api/releases", json={"version": version}, headers=KEY)
    assert started.status_code == 201
    return started.json()["id"]


def wait_for(client, done, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        release = client.get("/api/room").json()["release"]
        if done(release):
            return release
        time.sleep(0.05)
    raise AssertionError(f"Still {release['phase']}")


def test_the_whole_story_over_the_api(server):
    room = server.get("/api/room").json()
    assert room["release"] is None and [r["version"] for r in room["releases"]] == [
        "1.1",
        "1.2",
        "1.3",
        "1.4",
    ]
    begin(server, "1.2")
    assert server.post("/api/releases", json={"version": "1.1"}, headers=KEY).status_code == 409
    ended = wait_for(server, lambda r: r["phase"] == "ended")
    assert (ended["outcome"], ended["serving"]) == ("taken_back", "1.0")
    for entry in ended["thread"]:
        assert set(entry["facts"]) <= ended["facts"].keys()
    states = [w["state"] for w in ended["windows"]]
    assert states == ["healthy"] * 4 + ["suspect"] * 2 + ["rollback"] + ["verifying"] * 2 + ["resolved"]
    asked = server.post(
        f"/api/releases/{ended['id']}/questions", json={"text": "Why  only\nsome?"}, headers=KEY
    )
    assert asked.status_code == 202
    last = wait_for(server, lambda r: r["thread"][-1]["kind"] == "answer" and not r["thread"][-1]["pending"])
    assert [e["text"] for e in last["thread"][-2:]] == ["Why only some?", "Some books have no subtitle."]


def test_keeping_a_version_over_the_api(server):
    number = begin(server, "1.1")
    asked = wait_for(server, lambda r: r["question"])

    def decide(keep, question):
        body = {"question": question, "keep": keep}
        return server.post(f"/api/releases/{number}/decision", json=body, headers=KEY)

    assert asked["phase"] == "deciding" and 0 < asked["question"]["left_s"] <= STEPS.decide_windows * 0.2
    wrong = decide(True, asked["question"]["id"] + 1)
    assert wrong.status_code == 409 and "no longer open" in wrong.json()["detail"]
    assert decide(True, asked["question"]["id"]).json()["question"]["answered"]
    assert decide(False, asked["question"]["id"]).status_code == 409
    ended = wait_for(server, lambda r: r["phase"] == "ended")
    assert (ended["outcome"], ended["serving"], ended["question"]) == ("kept", "1.1", None)

    room = server.get("/api/room").json()
    assert room["app"]["serving"] == "1.1" and "1.1" not in [r["version"] for r in room["releases"]]
    back = next(r for r in room["releases"] if r["version"] == "1.0")
    assert {c["file"] for c in back["changes"]} == {"books.py", "app.py"}
    assert all(c["text"].startswith("Takes back the change of 1.1") for c in back["changes"])
    assert server.get("/shop/").headers["x-version"] == "1.1"


def test_past_releases_can_be_looked_at_again(server):
    number = begin(server, "1.3")
    ended = wait_for(server, lambda r: r["phase"] == "ended")
    history = server.get("/api/room").json()["history"]
    assert not history["lasting"] and history["trouble"] is None
    [past] = history["releases"]
    assert (past["id"], past["version"], past["from_version"]) == (number, "1.3", "1.0")
    assert server.get(f"/api/releases/{number}").json() == ended
    assert server.get("/api/releases/1").status_code == 404


def test_looking_is_open_and_changing_needs_the_key(server):
    assert server.get("/api/room").status_code == 200
    changing = [
        (method, route.path)
        for route in server.app.routes
        for method in getattr(route, "methods", None) or ()
        if method not in ("GET", "HEAD") and route.path != "/shop/{path:path}"
    ]
    assert len(changing) == 3
    for method, path in changing:
        url = path.replace("{number}", "1")
        body = {"version": "1.1", "text": "x", "question": 1, "keep": True}
        for headers in ({}, {"X-Guardian-Key": ""}, {"X-Guardian-Key": "test-kez"}):
            assert server.request(method, url, json=body, headers=headers).status_code == 401
    assert server.get("/api/room").json()["release"] is None


def test_other_websites_are_refused_even_with_the_key(server):
    for path in ("/api/releases", "/shop/checkout"):
        res = server.post(path, json={"version": "1.1"}, headers=KEY | {"Origin": "https://evil.test"})
        assert res.status_code == 403
    assert (
        "access-control-allow-origin"
        not in server.get("/api/room", headers={"Origin": "https://evil.test"}).headers
    )
    ours = server.get("/api/room", headers={"Origin": "https://pages.test"})
    assert ours.headers["access-control-allow-origin"] == "https://pages.test"


def test_the_shop_is_what_the_serving_version_answers(server):
    page = server.get("/shop/books/3")
    assert page.status_code == 200 and page.headers["x-version"] == "1.0" and "Night Trains" in page.text
    bought = server.post("/shop/checkout", headers={"Origin": "https://guardian.test"})
    assert bought.status_code == 200 and "Thank you" in bought.text


def test_a_sleeping_shop_says_so():
    slots = FakeSlots(a=None)
    parts = {"slots": slots, "web": slots.web(), "store": Memory()}
    with TestClient(create_app(SETTINGS, **parts, cfg=FAST, steps=STEPS)) as client:
        asleep = client.get("/shop/")  # Render itself answers 502 here, and that says nothing to a visitor
        assert asleep.status_code == 503 and "waking up" in asleep.text

        async def refuse(*_, **__):
            raise httpx.ConnectError("no")

        client.app.state.releases.web.request = refuse
        assert client.get("/shop/").status_code == 503


def test_the_shop_and_the_room_open_once_it_is_known_which_version_was_kept():
    class Slow(Memory):
        async def load(self, app, most):
            await asyncio.sleep(0.3)
            return await super().load(app, most)

    slots = FakeSlots()
    parts = {"slots": slots, "web": slots.web(), "store": Slow()}
    with TestClient(create_app(SETTINGS, **parts, cfg=FAST, steps=STEPS)) as client:
        for early in (client.get("/shop/"), client.get("/api/room")):
            assert early.status_code == 503 and "waking up" in early.text
        end = time.monotonic() + 5
        while client.get("/api/room").status_code == 503 and time.monotonic() < end:
            time.sleep(0.02)
        assert client.get("/shop/").headers["x-version"] == "1.0"


def test_the_room_is_sent_small_because_free_traffic_is_limited(server):
    res = server.get("/api/room", headers={"Accept-Encoding": "gzip"})
    assert res.headers["content-encoding"] == "gzip" and res.json()["app"]["serving"] == "1.0"
    assert int(res.headers["content-length"]) < len(res.content) / 2


@pytest.mark.parametrize("path", ["//evil.test/x", "/@evil.test", "/..%2f..%2fetc", "/http://evil.test"])
def test_the_shop_never_leads_anywhere_else(server, path):
    asked = []
    web = server.app.state.releases.web

    async def note(method, url, **_):
        asked.append(httpx.URL(url).host)
        return httpx.Response(200)

    web.request = note
    server.get(f"/shop{path}")
    assert asked == ["slot-a"]


@pytest.mark.parametrize("path", ["/api/reset", "/api/runs", "/api/evaluate", "/docs", "/openapi.json"])
def test_the_simulator_and_its_reset_are_not_here(server, path):
    assert server.get(path).status_code == 404 and server.post(path, headers=KEY).status_code in (404, 405)


def test_questions_are_limited(server):
    number = begin(server, "1.1")

    def ask(text, release=number):
        url = f"/api/releases/{release}/questions"
        return server.post(url, json={"text": text}, headers=KEY).status_code

    assert (ask(""), ask("x" * 301), ask(" \u0000\n")) == (422, 422, 422)
    assert [ask("How is it going?") for _ in range(STEPS.questions + 1)] == [202] * STEPS.questions + [429]
    assert ask("x", release=2) == 404


def test_no_key_ever_leaves_the_server(server):
    begin(server, "1.2")
    wait_for(server, lambda r: r["phase"] == "ended")
    text = server.get("/api/room").text
    for secret in (SETTINGS.key, SETTINGS.render_key, SETTINGS.ai_token, "db-password"):
        assert secret not in text


def test_the_server_starts_without_the_simulator_and_its_heavy_libraries():
    heavy = ("sklearn", "numpy", "sqlalchemy", "asyncpg", "app.sim")
    code = f"import sys, app.online.server; print([m for m in {heavy} if m in sys.modules])"
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT / "backend", capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "[]"


# -- Render ------------------------------------------------------------------------------------------------------------
def render(handler):
    slots = slots_for(SHOP, SETTINGS)
    patience = slots._api.timeout
    slots._api = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="https://render.test", timeout=patience
    )
    return slots


def services(request):
    name = request.url.params["name"]
    found = [
        {"service": {"id": n, "name": n, "ownerId": "me", "serviceDetails": {"url": f"https://{n}.test"}}}
        for n in (name, name + "-2")
    ]
    return httpx.Response(200, json=found)


def test_only_own_images_go_to_the_two_places():
    sent = []

    def handler(request):
        if request.method == "GET":
            return services(request)
        sent.append((request.url.path, json.loads(request.content)))
        return httpx.Response(201, json={"id": "d1"})

    async def go():
        slots = render(handler)
        await slots.find()
        await slots.deploy("b", "1.2")
        for slot, version in (("c", "1.2"), ("b", "9.9"), ("b", "1.2/../x"), ("guardian-trial", "1.2")):
            with pytest.raises(ValueError):
                await slots.deploy(slot, version)

    asyncio.run(go())
    assert sent == [("/services/guardian-slot-b/deploys", {"imageUrl": f"{IMAGE}:bookshop-1.2"})]


@pytest.mark.parametrize(
    "answer, why",
    [(httpx.Response(202, json={}), "still busy"), (httpx.Response(401, text="Unauthorized"), "401")],
)
def test_trouble_at_render_is_told_without_the_key(answer, why):
    async def go():
        slots = render(lambda request: services(request) if request.method == "GET" else answer)
        await slots.find()
        await slots.deploy("b", "1.2")

    with pytest.raises(HostError, match=why) as err:
        asyncio.run(go())
    assert "render-key" not in str(err.value)


@pytest.mark.parametrize("newest_first", [False, True], ids=["as Render does it", "as its manual says"])
def test_what_a_version_printed_is_read_in_order_and_without_the_lines_of_render(newest_first):
    asked = []

    def handler(request):
        if request.url.path != "/logs":
            return services(request)
        asked.append(dict(request.url.params))
        lines = [
            ("04:06.25", "==> Deploying"),
            ("04:07.325059968", "\x1b[31mTraceback\x1b[0m"),
            ("04:07.32505998", "ImportError: no"),
            ("04:08", "\x1b[1m==> Exited with status 1\x1b[0m"),
        ]
        logs = [{"timestamp": f"2026-01-02T03:{at}Z", "message": m} for at, m in lines]
        return httpx.Response(200, json={"logs": logs[::-1] if newest_first else logs})

    async def go():
        slots = render(handler)
        await slots.find()
        return await slots.printed("b", datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC))

    assert asyncio.run(go()) == ["Traceback", "ImportError: no"]
    assert asked[0]["resource"] == "guardian-slot-b" and asked[0]["ownerId"] == "me"
    assert asked[0]["direction"] == "backward" and asked[0]["startTime"] == "2026-01-02T03:04:05Z"


def test_a_look_is_given_up_sooner_than_an_order():
    """One that never comes back must not use up the time in which another could."""
    patience = {}

    def handler(request):
        patience[request.url.path.rsplit("/", 1)[1]] = request.extensions["timeout"]["read"]
        if request.url.path == "/services":
            return services(request)
        return httpx.Response(200, json={"id": "d1", "status": "live", "logs": []})

    async def go():
        slots = render(handler)
        await slots.find()
        await slots.status("b", await slots.deploy("b", "1.2"))
        await slots.printed("b", datetime.now(UTC))

    asyncio.run(go())
    assert patience["d1"] == patience["logs"] <= ReleaseConfig().log_timeout_s / 3 < patience["deploys"]


def test_a_missing_service_is_named():
    slots = render(lambda _: httpx.Response(200, json=[]))
    with pytest.raises(HostError, match="guardian-slot-a, found 0"):
        asyncio.run(slots.find())
    assert isinstance(slots, Slots)


# -- the apps ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", [p.name for p in APPS.iterdir() if p.is_dir()])
def test_every_app_says_truly_what_its_releases_change(key):
    app = load(key)
    for version in app.releases:  # it refuses a description that does not match the files
        for change in app.changes(version, app.first):
            assert change.diff
            places = sum(
                line[0] == "-" and (i == 0 or change.diff[i - 1][0] == "+")
                for i, line in enumerate(change.diff)
            )
            # One sentence cannot cover a second change in the same file. A new file has only new lines.
            assert places <= 1, f"{version} changes {change.file} in {places} places"
    assert not app.files(app.first).keys() - {p.name for p in (APPS / key / "base").iterdir()}


def test_changes_are_told_from_the_version_that_visitors_have():
    changes = {c.file: c for c in SHOP.changes("1.3", "1.1")}
    assert changes["checkout.py"].text == "The thank-you page shows a code for 10% off the next order"
    assert changes["app.py"].text.startswith("Takes back the change of 1.1")
    assert (
        "Takes back" in changes["books.py"].text and "12 euro" in changes["books.py"].text
    )  # both, in one file
    assert not SHOP.changes("1.3", "1.3")
    assert all(line[1:].strip() for c in changes.values() for line in c.diff)


@pytest.mark.parametrize(
    "wrong, why",
    [
        ({"limits": {"breach_windows": 99}}, "may not set"),
        ({"releases": [{"version": "1.1", "title": "x", "changes": {"app.py": "x"}}]}, "changes"),
    ],
)
def test_an_app_that_describes_itself_wrongly_is_refused(tmp_path, wrong, why):
    folder = shutil.copytree(APPS / "bookshop", tmp_path / "shop")
    about = json.loads((folder / "app.json").read_text())
    releases = [about["releases"][0], *wrong.pop("releases", [])]
    (folder / "app.json").write_text(json.dumps(about | {"releases": releases} | wrong))
    with pytest.raises(ValueError, match=why):
        App(folder)


def test_an_image_is_built_for_every_version():
    workflow = (ROOT / ".github/workflows/images.yml").read_text()
    built = re.search(r"for release in ([\d. ]+); do", workflow).group(1).split()
    assert built == [*SHOP.releases]


def test_a_connection_that_was_idle_is_not_used_again():
    """Or the server may hang up at the same moment, and a healthy app seems to fail."""
    opened = []

    async def serve(reader, writer):
        opened.append(1)
        while await reader.readline():
            while (await reader.readline()).strip():
                pass
            writer.write(b"HTTP/1.1 200 OK\r\ncontent-length: 0\r\n\r\n")
        writer.close()

    async def go():
        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/"
        async with asker() as web:
            await web.get(url)
            await web.get(url)
            assert len(opened) == 1  # it does keep a connection that is in use
            await asyncio.sleep(2.1)
            await web.get(url)
        server.close()

    asyncio.run(go())
    assert len(opened) == 2

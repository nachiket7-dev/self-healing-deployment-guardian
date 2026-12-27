"""The server that is on the internet: who may do what, and what it never gives away."""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.online.catalog import APPS, load
from app.online.server import OnlineSettings, asker, create_app, slots_for
from app.online.slots import IMAGE, HostError, Slots
from tests.online import FAST, SHOP, STEPS, FakeModel, FakeSlots

KEY = {"X-Guardian-Key": "test-key"}
SETTINGS = OnlineSettings(
    key="test-key",
    render_key="render-key",
    page="https://pages.test/guardian/",
    cors_origins=("https://pages.test", "https://guardian.test"),
    ai_token="ai-token",
)
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def server():
    slots = FakeSlots()
    app = create_app(SETTINGS, slots=slots, web=slots.web(), model=FakeModel(), cfg=FAST, steps=STEPS)
    with TestClient(app, base_url="https://guardian.test") as client:
        yield client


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
    assert room["release"] is None and [r["version"] for r in room["releases"]] == ["1.1", "1.2"]
    assert server.post("/api/releases", json={"version": "1.2"}, headers=KEY).status_code == 201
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


def test_looking_is_open_and_changing_needs_the_key(server):
    assert server.get("/api/room").status_code == 200
    changing = [
        (method, route.path)
        for route in server.app.routes
        for method in getattr(route, "methods", None) or ()
        if method not in ("GET", "HEAD") and route.path != "/shop/{path:path}"
    ]
    assert len(changing) == 2
    for method, path in changing:
        url = path.replace("{number}", "1")
        body = {"version": "1.1", "text": "x"}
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
    with TestClient(create_app(SETTINGS, slots=slots, web=slots.web(), cfg=FAST, steps=STEPS)) as client:
        assert client.get("/shop/").status_code == 502  # Render's own answer, passed on

        async def refuse(*_, **__):
            raise httpx.ConnectError("no")

        client.app.state.releases.web.request = refuse
        assert client.get("/shop/").status_code == 503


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
    server.post("/api/releases", json={"version": "1.1"}, headers=KEY)
    ask = lambda text: server.post("/api/releases/1/questions", json={"text": text}, headers=KEY).status_code  # noqa: E731
    assert (ask(""), ask("x" * 301)) == (422, 422)
    assert [ask("How is it going?") for _ in range(STEPS.questions + 1)] == [202] * STEPS.questions + [429]
    assert server.post("/api/releases/2/questions", json={"text": "x"}, headers=KEY).status_code == 404


def test_no_key_ever_leaves_the_server(server):
    server.post("/api/releases", json={"version": "1.2"}, headers=KEY)
    wait_for(server, lambda r: r["phase"] == "ended")
    text = server.get("/api/room").text
    for secret in (SETTINGS.key, SETTINGS.render_key, SETTINGS.ai_token):
        assert secret not in text


def test_the_server_starts_without_the_simulator_and_its_heavy_libraries():
    code = "import sys, app.online.server; print([m for m in ('sklearn', 'numpy', 'sqlalchemy', 'app.sim') if m in sys.modules])"
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT / "backend", capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "[]"


# -- Render ------------------------------------------------------------------------------------------------------------
def render(handler):
    slots = slots_for(SHOP, SETTINGS)
    slots._api = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://render.test")
    return slots


def services(request):
    name = request.url.params["name"]
    found = [
        {"service": {"id": n, "name": n, "serviceDetails": {"url": f"https://{n}.test"}}}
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


def test_a_missing_service_is_named():
    slots = render(lambda _: httpx.Response(200, json=[]))
    with pytest.raises(HostError, match="guardian-slot-a, found 0"):
        asyncio.run(slots.find())
    assert isinstance(slots, Slots)


# -- the apps ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", [p.name for p in APPS.iterdir() if p.is_dir()])
def test_every_app_says_truly_what_its_releases_change(key):
    app = load(key)
    for version in app.releases:
        assert app.changes(version)  # it refuses a description that does not match the files
        for change in app.changes(version):  # one sentence cannot cover a second change in the same file
            places = [
                i
                for i, line in enumerate(change.diff)
                if line[0] == "-" and (i == 0 or change.diff[i - 1][0] == "+")
            ]
            assert len(places) == 1, f"{version} changes {change.file} in {len(places)} places"
    assert not app.files(app.serving).keys() - {p.name for p in (APPS / key / "base").iterdir()}


def test_an_image_is_built_for_every_version():
    workflow = (ROOT / ".github/workflows/images.yml").read_text()
    built = re.search(r"for release in ([\d. ]+); do", workflow).group(1).split()
    assert built == [SHOP.serving, *SHOP.releases]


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

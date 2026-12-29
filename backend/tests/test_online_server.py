"""The server that is on the internet: who may do what, and what it never gives away."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app.domain.policy import ReleaseConfig
from app.online.asleep import LOOKS
from app.online.catalog import APPS, App, load
from app.online.helper import find
from app.online.helper.model import story
from app.online.server import OnlineSettings, asker, create_app, slots_for
from app.online.slots import IMAGE, HostError, Slots
from app.online.store import Memory
from app.online.visitors import Visitors, how_long
from tests.online import CRASH, FAST, SHOP, STEPS, FakeModel, FakeSlots, Shelf, run, usual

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
PATIENT = replace(STEPS, decide_windows=50)  # 10 s to answer, so that a slow computer manages it too


@pytest.fixture
def server():
    slots = FakeSlots()
    parts = {"slots": slots, "web": slots.web(), "model": FakeModel(), "store": Memory()}
    app = create_app(SETTINGS, **parts, cfg=FAST, steps=PATIENT)
    with TestClient(app, base_url="https://guardian.test") as client:
        yield client


def start(client, version="1.3", **headers):
    return client.post("/api/releases", json={"version": version}, headers=headers)


def begin(client, version) -> int:
    started = start(client, version)
    assert started.status_code == 201
    return started.json()["id"]


def visitor(number) -> dict:
    """Somebody else, as Cloudflare names them. These addresses are kept free for examples."""
    return {"CF-Connecting-IP": f"203.0.113.{number}"}


def opened(store=None, **limits) -> TestClient:
    """A guardian with other limits. Use it with `with`."""
    slots = FakeSlots(never=("1.3",))
    parts = {"slots": slots, "web": slots.web(), "model": FakeModel(), "store": store or Memory()}
    app = create_app(SETTINGS, **parts, cfg=FAST, steps=replace(STEPS, log_timeout_s=0, **limits))
    return TestClient(app, base_url="https://guardian.test")


def over(client) -> dict:
    return wait_for(client, lambda r: r["phase"] == "ended")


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
    assert start(server, "1.1").status_code == start(server, "1.1", **KEY).status_code == 409  # one at a time
    ended = over(server)
    assert (ended["outcome"], ended["serving"]) == ("taken_back", "1.0")
    for entry in ended["thread"]:
        assert set(entry["facts"]) <= ended["facts"].keys()
    states = [w["state"] for w in ended["windows"]]
    assert states == ["healthy"] * 4 + ["suspect"] * 2 + ["rollback"] + ["verifying"] * 2 + ["resolved"]
    said = server.post(f"/api/releases/{ended['id']}/questions", json={"text": "Why  only\nsome?"}).json()
    assert (said["who"], said["text"]) == ("helper", "Some books have no subtitle.")
    assert set(said["facts"]) <= ended["facts"].keys()


def test_only_the_one_who_started_a_release_may_answer_for_it(server):
    started = start(server, "1.1").json()
    number, ticket = started["id"], started["ticket"]
    asked = wait_for(server, lambda r: r["question"])

    def decide(keep, question, ticket="", **headers):
        body = {"question": question, "keep": keep, "ticket": ticket}
        return server.post(f"/api/releases/{number}/decision", json=body, headers=headers)

    question = asked["question"]["id"]
    assert asked["phase"] == "deciding" and 0 < asked["question"]["left_s"] <= PATIENT.decide_windows * 0.2
    for other in ("", "x", ticket[:-1]):
        res = decide(False, question, other)
        assert res.status_code == 403 and "the one who started" in res.json()["detail"]
    wrong = decide(True, question + 1, ticket)
    assert wrong.status_code == 409 and "no longer open" in wrong.json()["detail"]
    assert decide(True, question, ticket).json()["question"]["answered"]
    assert decide(False, question, ticket).status_code == 409
    ended = over(server)
    assert (ended["outcome"], ended["serving"], ended["question"]) == ("kept", "1.1", None)

    room = server.get("/api/room").json()
    assert room["app"]["serving"] == "1.1" and "1.1" not in [r["version"] for r in room["releases"]]
    back = next(r for r in room["releases"] if r["version"] == "1.0")
    assert {c["file"] for c in back["changes"]} == {"books.py", "app.py"}
    assert all(c["text"].startswith("Takes back the change of 1.1") for c in back["changes"])
    assert server.get("/shop/").headers["x-version"] == "1.1"


def test_the_owner_may_answer_too(server):
    number = begin(server, "1.1")
    question = wait_for(server, lambda r: r["question"])["question"]["id"]
    body = {"question": question, "keep": False}
    assert server.post(f"/api/releases/{number}/decision", json=body, headers=KEY).status_code == 200
    assert over(server)["outcome"] == "good"


def test_past_releases_can_be_looked_at_again(server):
    number = begin(server, "1.3")
    ended = over(server)
    history = server.get("/api/room").json()["history"]
    assert not history["lasting"] and history["trouble"] is None
    [past] = history["releases"]
    assert (past["id"], past["version"], past["from_version"]) == (number, "1.3", "1.0")
    assert server.get(f"/api/releases/{number}").json() == ended
    assert server.get("/api/releases/1").status_code == 404


def test_a_wrong_key_is_refused_although_none_is_needed(server):
    """Or the owner would believe that it was accepted, until a limit is reached."""
    changing = [
        (method, route.path)
        for route in server.app.routes
        for method in getattr(route, "methods", None) or ()
        if method not in ("GET", "HEAD") and route.path != "/shop/{path:path}"
    ]
    assert len(changing) == 4
    for method, path in changing:
        body = {"version": "1.1", "text": "x", "question": 1, "keep": True, "suggestion": 1, "accept": True}
        url, wrong = path.replace("{number}", "1"), {"X-Guardian-Key": "test-kez"}
        assert server.request(method, url, json=body, headers=wrong).status_code == 401
    assert server.get("/api/room").json()["release"] is None


# -- limits for visitors -----------------------------------------------------------------------------------------------
def test_one_visitor_may_start_only_so_many_releases_a_day():
    with opened(releases_each=2) as client:
        assert start(client, "1.1", **visitor(1)).status_code == 201  # it works, so it goes on for seconds
        assert start(client, **visitor(1)).status_code == 409  # refused, so it does not count
        over(client)
        assert start(client, **visitor(1)).status_code == 201
        over(client)
        full = start(client, **visitor(1))
        assert full.status_code == 429 and 86_000 < int(full.headers["retry-after"]) <= 86_400
        assert full.json()["detail"] == (
            "2 releases a day are the most for one internet connection. The next one is possible in 24 hours."
        )
        assert start(client, **visitor(1), **KEY).status_code == 201  # the owner has no limits
        over(client)
        assert start(client, **visitor(2)).status_code == 201


def test_everybody_together_may_start_only_so_many_and_a_restart_does_not_change_that():
    shelf = Shelf()
    with opened(shelf, releases_a_day=2) as client:
        assert client.get("/api/room").json()["limits"] == {"releases": 2, "left": 2, "next_at": None}
        begin(client, "1.3")
        over(client)
        assert client.get("/api/room").json()["limits"]["left"] == 1
        assert start(client, **KEY).status_code == 201  # it uses the same free hours, so it counts
        over(client)
    with opened(shelf, releases_a_day=2) as client:
        limits = client.get("/api/room").json()["limits"]
        again = datetime.fromisoformat(limits["next_at"]) - datetime.now(UTC)
        assert limits["left"] == 0 and 86_000 < again.total_seconds() < 86_400
        full = start(client, **visitor(9))
        assert full.status_code == 429 and full.json()["detail"].startswith(
            "2 releases a day are the most for every"
        )
        assert start(client, **KEY).status_code == 201


def test_a_release_of_yesterday_no_longer_counts():
    shelf, day = Shelf(), timedelta(days=1)
    with opened(shelf, releases_a_day=1, room_s=0) as client:
        begin(client, "1.3")
        over(client)
        client.app.state.releases.last.started -= day
        assert client.get("/api/room").json()["limits"]["left"] == 1 and start(client).status_code == 201


def test_the_count_for_everybody_fits_what_is_remembered():
    assert ReleaseConfig().releases_a_day <= ReleaseConfig().history


def test_questions_are_limited_and_the_helper_is_not_even_asked():
    with opened(questions_each=2, questions_a_day=3) as client:
        number, model = begin(client, "1.2"), client.app.state.helper.model
        over(client)

        def ask(who, text="Why?", release=number, **more):
            url = f"/api/releases/{release}/questions"
            return client.post(url, json={"text": text}, headers=visitor(who) | more)

        assert [ask(1, t).status_code for t in ("", "x" * 301, " \u0000\n")] == [422, 422, 422]  # not counted
        assert ask(1, release=2).status_code == 404
        assert [ask(who).status_code for who in (1, 1, 1, 2, 2)] == [200, 200, 429, 200, 429]
        assert "one internet connection" in ask(1).json()["detail"]
        assert "everybody together" in ask(3).json()["detail"]
        assert model.shown.count("Why?") == 3
        assert ask(1, **KEY).status_code == 200


def test_what_a_visitor_asks_is_shown_to_nobody_else_and_not_saved():
    shelf = Shelf()
    with opened(shelf) as client:
        number = begin(client, "1.2")
        url, words = f"/api/releases/{number}/questions", "Did my friend break it?"
        assert client.post(url, json={"text": words}).json()["who"] == "guardian"  # while it is going
        ended = over(client)
        assert client.post(url, json={"text": words}).json()["who"] == "helper"
        assert client.get(f"/api/releases/{number}").json() == ended
        assert words not in client.get("/api/room").text
    assert words not in str(shelf.rows)


def test_the_ticket_is_given_to_the_one_who_started_and_to_nobody_else():
    shelf = Shelf()
    with opened(shelf) as client:
        ticket = start(client).json()["ticket"]
        assert len(ticket) > 20 and ticket != start(client, **KEY).json().get("ticket")
        ended = over(client)
        for seen in (client.get("/api/room").text, client.get(f"/api/releases/{ended['id']}").text):
            assert ticket not in seen and "ticket" not in seen
    assert ticket not in str(shelf.rows)


def test_who_a_visitor_is():
    visitors, seen = Visitors(), {}

    def who(address=None, **headers):
        head = [(k.replace("_", "-").encode(), v.encode()) for k, v in headers.items()]
        head += [(b"cf-connecting-ip", address.encode())] if address else []
        return visitors.who(Request({"type": "http", "headers": head, "client": ("10.0.0.1", 1)}))

    seen = who("203.0.113.5")
    assert seen == who("203.0.113.5") == who("::ffff:203.0.113.5") != who("203.0.113.6")
    assert who("2001:db8:1:2::1") == who("2001:db8:1:2:9::9") != who("2001:db8:1:3::1")  # one home, two homes
    assert who() == who(x_forwarded_for="1.2.3.4") == who(true_client_ip="1.2.3.4")  # those can be made up
    assert (
        "203" not in seen
        and Visitors().who(Request({"type": "http", "headers": [], "client": None})) != who()
    )


@pytest.mark.parametrize(
    "seconds, words",
    [(0.5, "a moment"), (41.2, "42 seconds"), (200, "4 minutes"), (5400, "2 hours"), (86400, "24 hours")],
)
def test_how_long_to_wait_is_never_said_too_short(seconds, words):
    assert how_long(seconds) == words


def test_a_visitor_cannot_make_the_shop_look_slow_by_asking_for_page_after_page():
    with opened(pages_a_minute=3) as client:
        assert [client.get("/shop/", headers=visitor(1)).status_code for _ in range(4)] == [
            200,
            200,
            200,
            429,
        ]
        assert client.get("/shop/", headers=visitor(2)).status_code == 200


def test_a_large_request_is_not_read(server):
    def pieces():
        for _ in range(50):
            yield b"x" * 1000

    for body in (b"x" * 5000, pieces()):  # with and without its size written on it
        res = server.post("/api/releases", content=body, headers={"content-type": "application/json"})
        assert res.status_code == 413
    longest = {"text": "\U0001f600" * ReleaseConfig.question_length}
    assert len(json.dumps(longest)) < ReleaseConfig.request_bytes
    assert server.post("/api/releases/1/questions", json=longest).status_code == 404  # it was read


def test_search_engines_are_asked_not_to_wake_it(server):
    assert server.get("/robots.txt").text == "User-agent: *\nDisallow: /\n"


def test_it_says_whether_it_can_tell_visitors_apart(server):
    assert not server.get("/health").json()["knows_visitors_apart"]
    assert server.get("/health", headers=visitor(1)).json()["knows_visitors_apart"]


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


BROWSER = {"Accept": "text/html,application/xhtml+xml"}


def test_a_sleeping_shop_says_so_and_looks_again_by_itself():
    slots = FakeSlots(a=None)
    parts = {"slots": slots, "web": slots.web(), "store": Memory()}
    with TestClient(create_app(SETTINGS, **parts, cfg=FAST, steps=STEPS)) as client:
        asleep = client.get(
            "/shop/books/3", headers=BROWSER
        )  # Render itself answers 502 here, and nothing else
        assert asleep.status_code == 503 and "waking up" in asleep.text and "retry-after" in asleep.headers
        again = re.search(r'http-equiv="refresh" content="5;url=(.*?)"', asleep.text).group(1)
        assert again == "?looked=1"
        assert "?looked=2" in client.get(f"/shop/books/3{again}", headers=BROWSER).text
        for looked in (LOOKS, 999):  # a forgotten tab must not keep it awake for ever
            late = client.get(f"/shop/?looked={looked}", headers=BROWSER).text
            assert "stopped looking" in late and "refresh" not in late
        assert "?looked=1" in client.get("/shop/?looked=x9999", headers=BROWSER).text
        order = client.post("/shop/checkout", headers=BROWSER)
        assert order.status_code == 503 and "was not sent" in order.text and "refresh" not in order.text
        assert "waking up" in client.get("/shop/").json()["detail"]  # a program

        slots.running["b"] = "1.2"  # the only one there, and nobody vouches for it
        slots.running["a"] = "1.4"
        shut = client.get("/shop/", headers=BROWSER)
        assert shut.status_code == 503 and "1.0 is not running" in shut.text and "refresh" not in shut.text

        async def refuse(*_, **__):
            raise httpx.ConnectError("no")

        client.app.state.releases.web.request = refuse
        assert client.get("/shop/").status_code == 503


def test_the_shop_and_the_room_open_once_it_is_known_which_version_was_kept():
    answers = threading.Event()

    class Slow(Memory):
        async def load(self, app, most):
            while not answers.is_set():
                await asyncio.sleep(0.01)
            return await super().load(app, most)

    slots = FakeSlots()
    parts = {"slots": slots, "web": slots.web(), "store": Slow()}
    with TestClient(create_app(SETTINGS, **parts, cfg=FAST, steps=STEPS)) as client:
        for early in (client.get("/shop/"), client.get("/api/room")):
            assert early.status_code == 503 and "waking up" in early.text
        answers.set()
        end = time.monotonic() + 5
        while client.get("/api/room").status_code == 503 and time.monotonic() < end:
            time.sleep(0.02)
        assert client.get("/shop/").headers["x-version"] == "1.0"


def test_the_room_is_sent_small_because_free_traffic_is_limited(server):
    plain = server.get("/api/room", headers={"Accept-Encoding": "identity"})
    small = server.get("/api/room", headers={"Accept-Encoding": "gzip"})
    assert small.headers["content-encoding"] == "gzip" and "content-encoding" not in plain.headers
    assert small.json() == plain.json() and small.json()["app"]["serving"] == "1.0"
    assert int(small.headers["content-length"]) < len(plain.content) / 2


def test_a_page_that_has_the_room_already_is_only_told_so(server):
    first = server.get("/api/room")
    for tag in (first.headers["etag"], f"W/{first.headers['etag']}"):
        again = server.get("/api/room", headers={"If-None-Match": tag})
        assert (
            again.status_code == 304 and not again.content and again.headers["etag"] == first.headers["etag"]
        )
    begin(server, "1.2")
    changed = server.get("/api/room", headers={"If-None-Match": first.headers["etag"]})
    assert changed.status_code == 200 and changed.json()["release"]["version"] == "1.2"


def test_the_room_is_worked_out_once_for_everybody_who_watches():
    with opened(room_s=30) as client:
        plans, releases = [], client.app.state.releases
        plan = releases.plan
        releases.plan = lambda version: plans.append(version) or plan(version)
        for who in range(20):
            assert client.get("/api/room", headers=visitor(who)).status_code == 200
        assert plans == ["1.1", "1.2", "1.3", "1.4"]
        number = begin(client, "1.3")  # and yet whoever changes something sees it at once
        assert client.get("/api/room").json()["release"]["id"] == number
        assert plans.count("1.4") == 2  # the release itself may ask for a plan too, but not for this one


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


def test_no_key_ever_leaves_the_server(server):
    begin(server, "1.2")
    over(server)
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
    for version in app.versions:  # it refuses a description that does not match the files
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
        (
            {"releases": [SHOP.releases["1.1"], {**SHOP.releases["1.1"], "version": "1.1a"}]},
            "may be called 1.1a",
        ),
    ],
)
def test_an_app_that_describes_itself_wrongly_is_refused(tmp_path, wrong, why):
    folder = shutil.copytree(APPS / "bookshop", tmp_path / "shop")
    shutil.copytree(folder / "releases/1.1", folder / "releases/1.1a")
    about = json.loads((folder / "app.json").read_text())
    releases = [about["releases"][0], *wrong.pop("releases", [])]
    (folder / "app.json").write_text(json.dumps(about | {"releases": releases} | wrong))
    with pytest.raises(ValueError, match=why):
        App(folder)


# -- the answer sheet --------------------------------------------------------------------------------------------------
TRUTH = json.loads((APPS / "bookshop/truth.json").read_text())


def test_the_answer_sheet_covers_every_release_and_names_only_files_that_it_changes():
    assert [*TRUTH] == [*SHOP.releases]
    for version, truth in TRUTH.items():
        assert (truth["file"] is None) == (truth["ends"] == "good")
        assert truth["file"] is None or truth["file"] in SHOP.releases[version]["changes"]


@pytest.mark.parametrize("version", [v for v in TRUTH if v != "1.0"])
def test_the_answer_sheet_is_true(version):
    """The error comes from the file it names, in a real run of the real shop."""
    slots = FakeSlots(never=("1.3",))
    slots.words = CRASH if version == "1.3" else []
    _, r = run(version, slots, steps=replace(STEPS, watch_windows=10))
    truth, found = TRUTH[version], find(r)
    assert r.outcome == truth["ends"]
    changed = {f.key: f.title.split(":")[0] for f in r.facts() if f.kind == "change"}
    assert changed.get(found.suspect) == truth["file"]


def test_the_guardian_and_the_ai_never_get_the_answer_sheet():
    for file in (ROOT / "backend/app").rglob("*.py"):
        assert "truth.json" not in file.read_text(), file.name
    _, r = usual("1.2")
    seen = story(r) + json.dumps(r.shown())
    for truth in TRUTH.values():
        assert not any(sentence.strip() in seen for sentence in truth["text"].split(".") if sentence.strip())
    ignored = (ROOT / "backend/Dockerfile.online.dockerignore").read_text().split("\n")
    assert "apps/*/truth.json" in ignored


# -- the images --------------------------------------------------------------------------------------------------------
def listed() -> list[list[str]]:
    """What images.yml builds: the version, its release, and the file that is left out. It runs without any library."""
    command = [sys.executable, "-S", "-m", "app.online.catalog", "bookshop"]
    out = subprocess.run(command, cwd=ROOT / "backend", capture_output=True, text=True, check=True).stdout
    return [line.split() for line in out.splitlines()]


def test_an_image_is_built_for_every_version():
    workflow = (ROOT / ".github/workflows/images.yml").read_text()
    assert "python3 -m app.online.catalog bookshop" in workflow
    assert [version for version, *_ in listed()] == [*SHOP.versions]


def in_the_image(version: str, release: str, without: str | None = None) -> dict[str, str]:
    """Follows the Dockerfile's ARG and COPY lines by hand."""
    shop, given, files = APPS / "bookshop", {"RELEASE": release, "VERSION": version}, {}
    if without:
        given["WITHOUT"] = without
    for line in (shop / "Dockerfile").read_text().splitlines():
        word, _, rest = line.partition(" ")
        if word == "ARG" and "=" in rest:
            given.setdefault(*rest.split("="))
        elif word == "COPY":
            source, target = re.sub(r"\$(\w+)", lambda name: given[name[1]], rest).split()
            assert target == "./"
            path = shop / source
            files |= {f.name: f.read_text() for f in (path.iterdir() if path.is_dir() else [path])}
        elif word == "ENV":
            assert rest == "VERSION=$VERSION"
    return files


def test_each_image_holds_exactly_the_files_that_the_guardian_shows():
    for version, release, *without in listed():
        files = in_the_image(version, release, *without)
        assert {n: text for n, text in files.items() if not n.endswith(".txt")} == SHOP.files(version)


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

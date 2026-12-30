"""Releases of a guide to hiking trails, which asks the weather service of another company. When a page of it breaks, it
only says "Internal Server Error", as most apps do."""

from cases import Case, Edit, Outside

SEASONS = Edit(
    "trails.py",
    "Three trails are open for longer",
    (
        ('"climb_m": 180, "season": "April to October"', '"climb_m": 180, "season": "March to November"'),
        ('"climb_m": 950, "season": "June to September"', '"climb_m": 950, "season": "May to October"'),
        ('"climb_m": 150, "season": "March to November"', '"climb_m": 150, "season": "all year"'),
    ),
)
HOW_LONG = Edit(
    "pages.py",
    "The list of trails says how long each one takes",
    (('{t["name"]}</a>, {t["km"]:g} km</li>', '{t["name"]}</a>, {t["km"]:g} km, {hours(t):.1f} hours</li>'),),
)
GOOD_TO_KNOW = Edit(
    "pages.py",
    "The page of a trail says what to take along",
    (
        (
            "def trail_page(trail: dict) -> str:\n",
            """TAKE = (
    "a bottle of water",
    "good shoes",
    "a map, because phones do not work everywhere",
    "something against the rain",
)


def trail_page(trail: dict) -> str:
""",
        ),
        (
            '<p>Open: {trail["season"]}</p>\n',
            '<p>Open: {trail["season"]}</p>\n<p>Take along: {", ".join(TAKE)}</p>\n',
        ),
    ),
)
MORE_REPORTS = Edit(
    "reports.py",
    "The last 200 reports are kept instead of 50, and the thank-you text is friendlier",
    (
        ("deque(maxlen=50)", "deque(maxlen=200)"),
        ("<p>We have your report from", "<p>That helps others, thank you! We have your report from"),
    ),
)
WHO_ASKS = Edit(
    "weather.py",
    "The weather service is told who asks, as it wishes",
    (
        ("from urllib.request import urlopen\n", "from urllib.request import Request, urlopen\n"),
        (
            '    with urlopen(address, timeout=SETTINGS["WEATHER_WAIT_S"]) as answer:\n',
            '    question = Request(address, headers={"user-agent": "trails"})\n    with urlopen(question, timeout=SETTINGS["WEATHER_WAIT_S"]) as answer:\n',
        ),
    ),
)
TITLE = Edit(
    "app.py",
    "The first page has a title that says more",
    (('page("All trails", listing(TRAILS))', 'page("Ten trails, from easy to hard", listing(TRAILS))'),),
)
CALMER = Edit(
    "app.py",
    "Pages have bigger letters and are easier to read on a phone",
    (
        (
            """    return HTMLResponse(f'<!doctype html><html lang="en"><title>{title}</title><h1>{title}</h1>{body}</html>')""",
            """    phone = '<meta name="viewport" content="width=device-width">'
    style = "<style>body{font:18px/1.6 system-ui;max-width:40rem;margin:auto}</style>"
    top = f'<!doctype html><html lang="en">{phone}<title>{title}</title>{style}'
    return HTMLResponse(f"{top}<h1>{title}</h1>{body}</html>")""",
        ),
    ),
)
PATIENCE = Edit(
    "settings.json",
    "Waits up to 1.8 seconds for the weather instead of 1.5",
    (('"WEATHER_WAIT_S": 1.5', '"WEATHER_WAIT_S": 1.8'),),
)

CASES = (
    Case(
        key="trails-01",
        kind="missing value",
        title="Is it windy up there?",
        edits=(
            Edit(
                "pages.py",
                "The weather page says how strong the wind is",
                (
                    (
                        "    return f\"<p>{now['sky']}, {now['degrees']} degrees</p>\"",
                        '    wind = now["wind"]["km_h"]\n    return f"<p>{now[\'sky\']}, {now[\'degrees\']} degrees, wind {wind} km/h</p>"',
                    ),
                ),
            ),
            SEASONS,
        ),
        blame="pages.py",
        truth="In the valley nobody measures the wind, so the weather service says nothing about it for the two trails there. The new line expects it everywhere.",
        right="For some trails the weather service gives no wind, and the new line needs it.",
    ),
    Case(
        key="trails-02",
        kind="wrong type",
        title="Region by region",
        edits=(
            CALMER,
            Edit(
                "trails.py",
                "The plan puts trails of the same region next to each other",
                (
                    (
                        "    return [t for t in TRAILS if hours(t) <= most]\n",
                        '    by_region = sorted((t["region"], t) for t in TRAILS if hours(t) <= most)\n    return [t for _, t in by_region]\n',
                    ),
                ),
            ),
            PATIENCE,
        ),
        ends="never_served",
        blame="trails.py",
        truth="If two trails are in the same region, Python compares the trails themselves to put them in order. It cannot say which of two such records is smaller.",
        right="For two trails of the same region the sorting has to compare the trails themselves, and Python cannot do that.",
    ),
    Case(
        key="trails-03",
        kind="setting",
        title="Tidier settings",
        edits=(
            HOW_LONG,
            MORE_REPORTS,
            Edit(
                "settings.json",
                "The path to the weather is written without the slash at its beginning",
                (('"WEATHER_PATH": "/now/{region}"', '"WEATHER_PATH": "now/{region}"'),),
            ),
        ),
        ends="never_served",
        blame="settings.json",
        truth="The path is put right behind the address of the weather service. Without the slash the two run together, and nothing is there.",
        right="Without the slash the address of the weather service is put together wrongly, so the weather cannot be fetched.",
    ),
    Case(
        key="trails-04",
        kind="renamed",
        title="Our own words for the weather",
        edits=(
            Edit(
                "weather.py",
                "The weather comes in our own words, whatever the service calls it",
                (
                    (
                        "        return json.load(answer)\n",
                        '        said = json.load(answer)\n    return {"sky": said["sky"], "temperature": said["degrees"]}\n',
                    ),
                ),
            ),
            TITLE,
            SEASONS,
        ),
        ends="never_served",
        blame="weather.py",
        truth="What was called “degrees” is called “temperature” now, and the weather page still looks for “degrees”.",
        right="weather.py gives the temperature a new name, and the weather page still looks for the old one.",
    ),
    Case(
        key="trails-05",
        kind="contract",
        title="Trails by their name",
        edits=(
            MORE_REPORTS,
            Edit(
                "app.py",
                "A trail can also be opened by its name, which is easier to remember",
                (
                    (
                        '@app.get("/trails/{trail_id}")\n',
                        """@app.get("/trails/{name}")
def trail_by_name(name: str) -> HTMLResponse:
    for trail in TRAILS:
        if trail["name"].lower() == name.lower():
            return page(trail["name"], trail_page(trail))
    return HTMLResponse("No trail has this name", 404)


@app.get("/trails/{trail_id}")
""",
                    ),
                ),
            ),
            GOOD_TO_KNOW,
        ),
        ends="never_served",
        blame="app.py",
        truth="The new address stands before the old one and looks the same, so it also gets the numbers. No trail is called 1, and so nothing is found.",
        right="The new address by name catches the old addresses with a number too, and finds no trail with such a name.",
    ),
    Case(
        key="trails-06",
        kind="rare",
        title="How steep is it?",
        edits=(
            WHO_ASKS,
            Edit(
                "pages.py",
                "The page of a trail says how steep it is",
                (
                    (
                        '    return f"""<p>{trail["km"]:g} km, {trail["climb_m"]} m up, about {hours(trail):.1f} hours</p>\n',
                        '    metres = trail["km"] * 1000 / trail["climb_m"]\n    return f"""<p>{trail["km"]:g} km, {trail["climb_m"]} m up, about {hours(trail):.1f} hours</p>\n<p>It goes up one metre every {metres:.0f} metres</p>\n',
                    ),
                ),
            ),
            SEASONS,
        ),
        blame="pages.py",
        truth="The trail around the lake does not go up at all. The new line divides by its 0 metres.",
        right="One trail is flat, with 0 metres up, and the new line divides by that number.",
    ),
    Case(
        key="trails-07",
        kind="shows elsewhere",
        title="Found at once",
        edits=(
            WHO_ASKS,
            Edit(
                "trails.py",
                "A trail is found by its number at once, without looking through all of them",
                (
                    (
                        "\n\ndef find(trail_id: int) -> dict | None:\n",
                        '\nTRAILS = {t["id"]: t for t in TRAILS}\n\n\ndef find(trail_id: int) -> dict | None:\n',
                    ),
                    (
                        '    return next((t for t in TRAILS if t["id"] == trail_id), None)\n',
                        "    return TRAILS.get(trail_id)\n",
                    ),
                    (
                        "[t for t in TRAILS if hours(t) <= most]",
                        "[t for t in TRAILS.values() if hours(t) <= most]",
                    ),
                ),
            ),
        ),
        ends="never_served",
        blame="trails.py",
        truth="TRAILS is not a list of trails any more, but trails by their number. The first page still goes through it as if it were a list, and so it gets only the numbers.",
        right="TRAILS has another form now, sorted by number, and the first page still uses it as a list of trails.",
    ),
    Case(
        key="trails-08",
        kind="turned round",
        title="Not the same report twice",
        edits=(
            Edit(
                "reports.py",
                "Whoever presses the button twice does not send the same report again",
                (
                    (
                        "from collections import deque\n",
                        "from collections import deque\n\nfrom fastapi import HTTPException\n",
                    ),
                    (
                        '    LAST.append(trail["name"])\n',
                        '    if LAST and LAST[-1] != trail["name"]:\n        raise HTTPException(409, "You have just sent this report")\n    LAST.append(trail["name"])\n',
                    ),
                ),
            ),
            GOOD_TO_KNOW,
        ),
        blame="reports.py",
        truth="The condition is the wrong way round. It refuses a report if it is about another trail than the last one, and that is nearly always so.",
        right="The comparison is the wrong way round, so reports about another trail than the last one are refused instead of repeated ones.",
    ),
    Case(
        key="trails-09",
        kind="holds everything up",
        title="For many people at once",
        edits=(
            SEASONS,
            Edit(
                "app.py",
                "All pages are async now, so that the app can serve more people at once",
                (
                    ("def home() -> HTMLResponse:", "async def home() -> HTMLResponse:"),
                    ("def one_trail(trail_id: int)", "async def one_trail(trail_id: int)"),
                    ("def weather(trail_id: int)", "async def weather(trail_id: int)"),
                    ("def plan(hours: float)", "async def plan(hours: float)"),
                    ("def new_report(trail_id: int)", "async def new_report(trail_id: int)"),
                ),
            ),
            GOOD_TO_KNOW,
        ),
        blame="app.py",
        truth="An async page must not wait for something the ordinary way. While the app waits for the weather service, it now does nothing else, and all others have to wait too.",
        right="Waiting for the weather service now stops the whole app, because the page is async but waits in the ordinary way, so other requests have to wait as well.",
    ),
    Case(
        key="trails-10",
        kind="asks too often",
        title="The weather everywhere",
        edits=(
            CALMER,
            PATIENCE,
            Edit(
                "weather.py",
                "Asks for the weather in all four regions at the same time, so that a page can show all of it later",
                (
                    (
                        "import json\nimport os\n",
                        "import json\nimport os\nfrom concurrent.futures import ThreadPoolExecutor\n",
                    ),
                    (
                        "def now_in(region: str) -> dict:\n",
                        """REGIONS = ("north", "south", "high", "valley")


def now_in(region: str) -> dict:
    with ThreadPoolExecutor(len(REGIONS)) as pool:
        everywhere = dict(zip(REGIONS, pool.map(ask, REGIONS), strict=True))
    return everywhere[region]


def ask(region: str) -> dict:
""",
                    ),
                ),
            ),
        ),
        blame="weather.py",
        truth="Each weather page now asks the weather service four times instead of once. That is more than the service allows, and it refuses some of the questions.",
        right="Every weather page asks the service four times now, too often for it, so it refuses some of them.",
    ),
    Case(
        key="trails-11",
        kind="innocent",
        title="Good manners",
        edits=(WHO_ASKS, TITLE),
        outside=Outside("weather service slow"),
        truth="The weather service of the other company was very slow for a while. Both versions gave up waiting for it.",
        right="Both versions could not get the weather at the same time, so the weather service was in trouble and the release is not to blame.",
    ),
    Case(
        key="trails-12",
        kind="innocent",
        title="Warmer words for the weather",
        edits=(
            MORE_REPORTS,
            Edit(
                "pages.py",
                "The weather page has a whole sentence",
                (
                    (
                        "<p>{now['sky']}, {now['degrees']} degrees</p>",
                        "<p>Right now there is {now['sky']}, and it has {now['degrees']} degrees.</p>",
                    ),
                ),
            ),
        ),
        outside=Outside("weather service gives nonsense"),
        truth="The weather service of the other company was moving and sent a page for people instead of the weather. Neither version could read that.",
        right="Both versions failed on the weather at the same time, so the weather service was in trouble and the release is not to blame.",
    ),
    Case(
        key="trails-13",
        kind="innocent",
        title="Open for longer",
        edits=(SEASONS, HOW_LONG),
        outside=Outside("both places slow"),
        truth="Both places were slow for a while, so both versions were.",
        right="Both versions got slow at the same time, so the release is not to blame.",
    ),
    Case(
        key="trails-14",
        kind="innocent",
        title="What to take along",
        edits=(GOOD_TO_KNOW, PATIENCE),
        outside=Outside("place down"),
        truth="The place where the new version ran did not answer for a while. No page could be reached, and later all of them worked again.",
        right="Every page failed at once with an answer that does not come from the app, so the place was down and not the release bad.",
    ),
)

"""Releases of an API for renting bikes in a city. When it breaks, it says what the error was but not where."""

from cases import Case, Edit, Outside

ORDER = Edit(
    "stations.py",
    "Stations are in order of their number, which is how they stand on the map",
    (('FROM stations ORDER BY name"', 'FROM stations ORDER BY id"'),),
)
QUESTIONS = Edit(
    "stations.py",
    "The questions to the database stand together at the top of the file",
    (
        (
            "from database import rows\n",
            'from database import rows\n\nEVERY = "SELECT id, name, places FROM stations ORDER BY name"\nONE = "SELECT id, name, places FROM stations WHERE id = ?"\nBIKES = "SELECT id, battery FROM bikes WHERE station_id = ? ORDER BY battery DESC"\n',
        ),
        ('return rows("SELECT id, name, places FROM stations ORDER BY name")', "return rows(EVERY)"),
        (
            'return rows("SELECT id, battery FROM bikes WHERE station_id = ? ORDER BY battery DESC", station_id)',
            "return rows(BIKES, station_id)",
        ),
        (
            'found = rows("SELECT id, name, places FROM stations WHERE id = ?", station_id)',
            "found = rows(ONE, station_id)",
        ),
    ),
)
WHERE = Edit(
    "rides.py",
    "Whoever starts a ride also hears where it began and how full the battery is",
    (
        (
            'return {"ride": number, "bike": bike["id"]}',
            'return {"ride": number, "bike": bike["id"], "station": station_id, "battery": bike["battery"]}',
        ),
    ),
)
MINUTES = Edit(
    "riders.py",
    "The account says for how many minutes somebody rode",
    (
        (
            '    return {"name": rider["name"], "plan": rider["plan"], "rides": len(last), "euro": round(cost, 2)}',
            """    return {
        "name": rider["name"],
        "plan": rider["plan"],
        "rides": len(last),
        "minutes": sum(ride["minutes"] for ride in last),
        "euro": round(cost, 2),
    }""",
        ),
    ),
)
FAMILY = Edit(
    "prices.py",
    "A new plan for families, and the plan for a year costs a little more",
    (
        (
            '    "year": {"start": 0.0, "minute": 0.05},\n',
            '    "family": {"start": 0.5, "minute": 0.08},\n    "year": {"start": 0.0, "minute": 0.06},\n',
        ),
    ),
)
CALL = Edit(
    "app.py",
    "The first address also says whom to call when a bike is broken",
    (
        (
            'JSONResponse({"stations": all_stations()})',
            'JSONResponse({"broken_bike": "Call 0800 2453, day and night", "stations": all_stations()})',
        ),
    ),
)
THIRTY = Edit(
    "settings.json",
    "An account shows the last 30 rides instead of 20",
    (('"RIDES_SHOWN": 20', '"RIDES_SHOWN": 30'),),
)

CASES = (
    Case(
        key="bikes-01",
        kind="missing value",
        title="How far can I get?",
        edits=(
            MINUTES,
            Edit(
                "stations.py",
                "A station says how far its best bike goes",
                (
                    (
                        'return {**found[0], "bikes": bikes, "free": found[0]["places"] - len(bikes)}',
                        'farthest = bikes[0]["battery"] // 2  # a full battery is enough for 50 km\n    return {**found[0], "bikes": bikes, "free": found[0]["places"] - len(bikes), "farthest_km": farthest}',
                    ),
                ),
            ),
        ),
        blame="stations.py",
        truth="At two of the eight stations no bike stands right now. There the list of bikes is empty, and the new line takes the first one all the same.",
        right="Some stations have no bikes, and the new line needs at least one.",
    ),
    Case(
        key="bikes-02",
        kind="setting",
        title="Clearer names",
        edits=(
            Edit(
                "settings.json",
                "The file of the database is called like the project",
                (('"DATABASE": "bikes.db"', '"DATABASE": "city-bikes.db"'),),
            ),
            FAMILY,
            WHERE,
        ),
        ends="never_served",
        blame="settings.json",
        truth="There is no database under the new name. The app then gets a new, empty one, without any tables.",
        right="The settings name a database file that does not exist, so the app finds none of its tables.",
    ),
    Case(
        key="bikes-03",
        kind="slow",
        title="The most popular stations first",
        edits=(
            FAMILY,
            THIRTY,
            Edit(
                "stations.py",
                "The stations whose bikes are ridden most come first",
                (
                    (
                        '    return rows("SELECT id, name, places FROM stations ORDER BY name")\n',
                        """    stations = rows("SELECT id, name, places FROM stations")
    ridden = [ride["bike_id"] for ride in rows("SELECT * FROM rides")]
    return sorted(stations, key=lambda s: -sum(ridden.count(bike["id"]) for bike in bikes_at(s["id"])))
""",
                    ),
                ),
            ),
        ),
        blame="stations.py",
        truth="For every visit it loads all 200,000 rides out of the database and counts them one by one.",
        right="For every visit it reads all the rides from the database and counts them itself, and that takes long.",
    ),
    Case(
        key="bikes-04",
        kind="contract",
        title="Rides for everybody",
        edits=(
            QUESTIONS,
            Edit(
                "app.py",
                "Every rider can start a ride, not only the first one",
                (
                    (
                        "def start_ride(station_id: int) -> JSONResponse:\n    return JSONResponse(start(station_id, rider_id=1))",
                        "def start_ride(station_id: int, rider_id: int) -> JSONResponse:\n    return JSONResponse(start(station_id, rider_id))",
                    ),
                ),
            ),
            MINUTES,
        ),
        ends="never_served",
        blame="app.py",
        truth="Whoever starts a ride now has to say for which rider. All who start one as before, without that, are refused.",
        right="Starting a ride now needs a rider_id, and the requests that worked before do not send one, so they are refused.",
    ),
    Case(
        key="bikes-05",
        kind="never starts",
        title="Half the price for students",
        edits=(
            WHERE,
            Edit(
                "prices.py",
                "Students always pay half of what others pay for a minute",
                (
                    (
                        '"student": {"start": 0.0, "minute": 0.1}',
                        '"student": {"start": 0.0, "minute": PLANS["single"]["minute"] / 2}',
                    ),
                ),
            ),
            CALL,
        ),
        ends="never_served",
        blame="prices.py",
        truth="The line looks into the list of plans while that list is still being made. At that moment it does not exist yet.",
        right="It uses PLANS inside PLANS, before that exists, so the app breaks when it starts.",
    ),
    Case(
        key="bikes-06",
        kind="used up",
        title="Not too many at once",
        edits=(
            Edit(
                "rides.py",
                "No more than thirty rides can go on at the same time",
                (
                    (
                        "from stations import bikes_at\n",
                        "from stations import bikes_at\n\nRIDING = set()\n",
                    ),
                    (
                        "    bike = bikes_at(station_id)[0]\n",
                        '    if len(RIDING) >= 30:\n        raise RuntimeError("too many rides at the same time")\n    bike = bikes_at(station_id)[0]\n',
                    ),
                    (
                        '    return {"ride": number, "bike": bike["id"]}',
                        '    RIDING.add(number)\n    return {"ride": number, "bike": bike["id"]}',
                    ),
                ),
            ),
            QUESTIONS,
            FAMILY,
        ),
        blame="rides.py",
        truth="Each ride is written down as one that goes on, and nothing ever takes it off again. After thirty rides the app thinks that thirty people are riding, for ever.",
        right="Rides are added to the list but never taken off when they end, so after thirty rides nobody can start one any more.",
    ),
    Case(
        key="bikes-07",
        kind="shows elsewhere",
        title="Less memory",
        edits=(
            CALL,
            Edit(
                "database.py",
                "Rows are read one after the other instead of all at once, which takes less memory",
                (
                    ("import sqlite3\n", "import sqlite3\nfrom collections.abc import Iterator\n"),
                    (
                        "def rows(query: str, *values) -> list[dict]:",
                        "def rows(query: str, *values) -> Iterator[dict]:",
                    ),
                    (
                        "        return [dict(row) for row in db.execute(query, values)]\n",
                        "        for row in db.execute(query, values):\n            yield dict(row)\n",
                    ),
                ),
            ),
            MINUTES,
        ),
        ends="never_served",
        blame="database.py",
        truth="The function used to give a list. Now it gives the rows one by one, and the other files still take it for a list, in which one can ask for the first.",
        right="rows() does not give a list any more but one row after the other, and the code for stations still uses it as a list.",
    ),
    Case(
        key="bikes-08",
        kind="missing column",
        title="When did it begin?",
        edits=(
            Edit(
                "rides.py",
                "The database keeps the time at which a ride began",
                (
                    (
                        '"INSERT INTO rides (rider_id, bike_id) VALUES (?, ?)"',
                        "\"INSERT INTO rides (rider_id, bike_id, began) VALUES (?, ?, datetime('now'))\"",
                    ),
                ),
            ),
            ORDER,
        ),
        ends="never_served",
        blame="rides.py",
        truth="The database has no column called “began”. Somebody has to add it there before the new version runs.",
        right="The new code writes into a column called “began”, and the database does not have it.",
    ),
    Case(
        key="bikes-09",
        kind="too strict",
        title="No more nonsense on the bill",
        edits=(
            THIRTY,
            WHERE,
            Edit(
                "prices.py",
                "A ride with an impossible length is noticed before somebody pays for it",
                (
                    (
                        "    rates = PLANS[plan]\n",
                        '    if not 0 < minutes < 60:\n        raise ValueError(f"a ride cannot take {minutes} minutes")\n    rates = PLANS[plan]\n',
                    ),
                ),
            ),
        ),
        ends="never_served",
        blame="prices.py",
        truth="Rides of exactly 60 minutes are real, and the new check refuses them. Who has one among the last rides cannot see the account any more.",
        right="The new check refuses rides of 60 minutes, which are real, so the accounts with such a ride break.",
    ),
    Case(
        key="bikes-10",
        kind="never forgets",
        title="Fair for everybody",
        edits=(
            Edit(
                "riders.py",
                "Programs that ask for the same account again and again have to wait",
                (
                    (
                        '"""What a rider has done so far, and what that costs."""\n\nfrom database import SETTINGS, rows\nfrom prices import price\n',
                        '"""What a rider has done so far, and what that costs."""\n\nimport time\nfrom collections import Counter\n\nfrom database import SETTINGS, rows\nfrom prices import price\n\nASKED = Counter()\n',
                    ),
                    (
                        "def account(rider_id: int) -> dict:\n",
                        "def account(rider_id: int) -> dict:\n    ASKED[rider_id] += 1\n    time.sleep(0.15 * (ASKED[rider_id] - 1))\n",
                    ),
                ),
            ),
            CALL,
        ),
        blame="riders.py",
        truth="It counts how often an account was asked for and never starts again from zero. So everybody waits longer each time, however long ago the last visit was.",
        right="The count only grows and is never set back, so each visit to an account takes longer than the one before.",
    ),
    Case(
        key="bikes-11",
        kind="innocent",
        title="More on the bill",
        edits=(MINUTES, FAMILY),
        outside=Outside("rides moved away"),
        truth="Somebody had renamed the table with the rides in the database that both versions use, and later gave it its name back. Meanwhile neither of them could find a ride.",
        right="Both versions missed the same table at the same time, so something was wrong with the database that they share and the release is not to blame.",
    ),
    Case(
        key="bikes-12",
        kind="innocent",
        title="Where did I start?",
        edits=(THIRTY, WHERE),
        outside=Outside("database busy"),
        truth="Another program wrote so much into the database that both versions had to wait before they could start a ride.",
        right="Starting a ride got slow for both versions at the same time, so the shared database was busy and the release is not to blame.",
    ),
    Case(
        key="bikes-13",
        kind="innocent",
        title="As on the map",
        edits=(ORDER, CALL),
        outside=Outside("place down"),
        truth="The place where the new version ran did not answer for a while. No request got through, and later all of them did again.",
        right="Every request failed at once with an answer that does not come from the app, so the place was down and not the release bad.",
    ),
)

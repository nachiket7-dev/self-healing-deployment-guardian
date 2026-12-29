"""Releases of an API for parcels. When it breaks, it says what the error was, but not where in the code."""

from . import Case, Edit, Outside

TEN_CENTS = Edit(
    "prices.py",
    "Prices are rounded to ten cents",
    (('kg * float(now["each_kg"]), 2)', 'kg * float(now["each_kg"]), 1)'),),
)
STEPS = Edit(
    "prices.py",
    "Prices are rounded to ten cents, and the sum is made in steps",
    (
        ("def price(", "DIGITS = 1  # ten cents\n\n\ndef price("),
        (
            '    return round(float(now["start"]) + kg * float(now["each_kg"]), 2)',
            '    start = float(now["start"])\n    each_kg = float(now["each_kg"])\n    for_the_weight = kg * each_kg\n    return round(start + for_the_weight, DIGITS)',
        ),
    ),
)
WHO_ASKS = Edit(
    "rates.py",
    "Tells the rates service who is asking",
    (('/{country}")', '/{country}", headers={"User-Agent": "parcels"})'),),
)
OWN_LINE = Edit(
    "labels.py",
    "The country stands on its own line",
    (("f\"{parcel['country']}-{parcel['town']}\"", "parcel['town'], parcel['country']"),),
)
WHICH = Edit(
    "app.py",
    "The first page also says which version it is",
    (('{"parcels": len(all_parcels())}', '{"parcels": len(all_parcels()), "version": VERSION}'),),
)
ALL_THERE_IS = Edit(
    "app.py",
    "The first page also says which version it is, and what can be asked for",
    (
        (
            '    return {"parcels": len(all_parcels())}',
            """    return {
        "parcels": len(all_parcels()),
        "version": VERSION,
        "ask for": [
            "/parcels/1",
            "/parcels/1/label",
            "/price?kg=2&to=FR",
        ],
    }""",
        ),
    ),
)
MOVED = Edit("parcels.py", "Greta Nowak has moved", (("Dluga 22", "Dluga 24"),))
TO = Edit(
    "labels.py",
    "The label begins with “To:”",
    (('lines = [parcel["name"]', 'lines = ["To:", parcel["name"]'),),
)
HEAD = '"""Makes the text of a label."""\n'
WEIGHTS = ("2.0", "0.8", "5.5", "1.2", "3.1", "0.4", "7.9", "2.6", "4.0", "1.0")


def wait(ms: int, says: str) -> Edit:
    return Edit("settings.json", says, (('"RATES_WAIT_MS": 1000', f'"RATES_WAIT_MS": {ms}'),))


LONGER = wait(1500, "Waits up to one and a half seconds for the rates service")

CASES = (
    Case(
        key="parcels-01",
        kind="missing value",
        title="Call before you come",
        edits=(
            Edit(
                "labels.py",
                "The label shows the phone number",
                (
                    (
                        "f\"{parcel['kg']} kg\"]",
                        "f\"{parcel['kg']} kg\", \"Tel. \" + parcel['phone'].replace(' ', '')]",
                    ),
                ),
            ),
            STEPS,
        ),
        blame="labels.py",
        truth="Three of the ten people gave no phone number. The new line expects one from everybody.",
        right="Some parcels have no phone number, and the new line on the label needs one.",
    ),
    Case(
        key="parcels-02",
        kind="wrong type",
        title="Simpler sums",
        edits=(
            LONGER,
            Edit(
                "prices.py",
                "The sum is easier to read",
                (
                    (
                        'float(now["start"]) + kg * float(now["each_kg"])',
                        'now["start"] + kg * now["each_kg"]',
                    ),
                ),
            ),
            OWN_LINE,
        ),
        ends="never_served",
        blame="prices.py",
        truth="The rates service sends its numbers as text. The old line turned them into numbers first, and the new one does not.",
        right="The rates are text and have to be turned into numbers first, and the new line does not do that any more.",
    ),
    Case(
        key="parcels-03",
        kind="setting",
        title="The new rates",
        edits=(
            WHO_ASKS,
            STEPS,
            Edit(
                "settings.json",
                "Uses version 2 of the rates service",
                (('"RATES_PATH": "/rates"', '"RATES_PATH": "/v2/rates"'),),
            ),
        ),
        ends="never_served",
        blame="settings.json",
        truth="The rates service has nothing at the new address and answers 404, not found.",
        right="The new address of the rates service in the settings does not exist there (404, not found).",
    ),
    Case(
        key="parcels-04",
        kind="renamed",
        title="Names that say what they mean",
        edits=(
            Edit(
                "parcels.py",
                "The weight of a parcel has a clearer name in the code",
                tuple((f'"kg": {w}}}', f'"weight_kg": {w}}}') for w in WEIGHTS),
            ),
            WHICH,
        ),
        ends="never_served",
        blame="parcels.py",
        truth="The weight is called “weight_kg” now, and the label still looks for “kg”.",
        right="The weight has a new name in parcels.py, and the code for the label still looks for the old name “kg”.",
    ),
    Case(
        key="parcels-05",
        kind="slow",
        title="Addresses are checked",
        edits=(
            ALL_THERE_IS,
            Edit(
                "labels.py",
                "The label warns if an address has no house number",
                (
                    (HEAD, f'{HEAD}\nimport re\n\nSTREET = re.compile(r"([A-Za-z]+ ?)+ \\d+")\n'),
                    (
                        '    return "\\n".join(lines)',
                        "    if not STREET.fullmatch(parcel['street']):\n        lines.append('CHECK THE ADDRESS')\n    return \"\\n\".join(lines)",
                    ),
                ),
            ),
        ),
        blame="labels.py",
        truth="For a long street without a number the search pattern tries millions of ways to split the text. That takes seconds, and the whole app stands still meanwhile.",
        right="The new check of the address (the search pattern) takes extremely long for some addresses, and holds everything up.",
    ),
    Case(
        key="parcels-06",
        kind="contract",
        title="Printing is an action",
        edits=(
            TO,
            Edit(
                "app.py",
                "Making a label is an action, so people ask for it with POST",
                (('@app.get("/parcels/{number}/label")', '@app.post("/parcels/{number}/label")'),),
            ),
        ),
        ends="never_served",
        blame="app.py",
        truth="A label can only be asked for with POST now. Whoever still uses GET, as everybody did, is refused.",
        right="Labels now need POST, so the requests with GET are refused.",
    ),
    Case(
        key="parcels-07",
        kind="never starts",
        title="A key for the rates service",
        edits=(
            Edit(
                "rates.py",
                "Sends our key to the rates service",
                (
                    (
                        '"settings.json").read_text())\n',
                        '"settings.json").read_text())\nKEY = os.environ["RATES_KEY"]\n',
                    ),
                    ('/{country}")', '/{country}", headers={"X-Key": KEY})'),
                ),
            ),
            LONGER,
            STEPS,
        ),
        ends="never_served",
        blame="rates.py",
        truth="The app now needs a value called RATES_KEY from the computer that it runs on, and nobody has set it there.",
        right="It needs the value RATES_KEY from its surroundings, and that was not set where it runs.",
    ),
    Case(
        key="parcels-08",
        kind="used up",
        title="One label after the other",
        edits=(
            MOVED,
            WHO_ASKS,
            Edit(
                "labels.py",
                "The printer makes one label after the other, with a form for customs where it is needed",
                (
                    (HEAD, f"{HEAD}\nfrom threading import Lock\n\nPRINTER = Lock()\n"),
                    (
                        "def label(parcel: dict) -> str:\n",
                        "def label(parcel: dict) -> str:\n    PRINTER.acquire()\n    if parcel['country'] in ('CH', 'NO'):\n        return f\"CUSTOMS FORM for {parcel['name']}, {parcel['kg']} kg\"\n",
                    ),
                    ('    return "\\n".join(lines)', '    PRINTER.release()\n    return "\\n".join(lines)'),
                ),
            ),
        ),
        blame="labels.py",
        truth="For parcels to Switzerland and Norway the printer is taken and not given back. From then on every other label waits for ever.",
        right="For parcels that need customs the lock (the printer) is taken and never given back, so every label after that waits for ever.",
    ),
    Case(
        key="parcels-09",
        kind="rare",
        title="Tracking numbers",
        edits=(
            STEPS,
            Edit(
                "parcels.py",
                "A parcel has a tracking number that ends with a letter, to notice typing mistakes",
                (
                    ("waiting: list[int] = []\n", 'waiting: list[int] = []\nLETTERS = "ABCDEFGHK"\n'),
                    (
                        '    return next((p for p in PARCELS if p["number"] == number), None)\n',
                        '    found = next((p for p in PARCELS if p["number"] == number), None)\n    return found and {**found, "tracking": f"TR{number:04}{LETTERS[number * 7 % 10]}"}\n',
                    ),
                ),
            ),
        ),
        blame="parcels.py",
        truth="There are nine letters, and the calculation gives numbers from 0 to 9. For one parcel it asks for a tenth letter that is not there.",
        right="The list of letters is too short: for some parcels the calculation asks for a letter that is not there.",
    ),
    Case(
        key="parcels-10",
        kind="shows elsewhere",
        title="Rates are remembered",
        edits=(
            TEN_CENTS,
            Edit(
                "rates.py",
                "Rates are kept for a minute, so that we ask the rates service less often",
                (
                    ("import os\nfrom pathlib", "import os\nimport time\nfrom pathlib"),
                    (
                        '"settings.json").read_text())\n',
                        '"settings.json").read_text())\nKEPT = {}\n',
                    ),
                    (
                        "def rate(country: str) -> dict:\n",
                        "def rate(country: str) -> dict:\n    if country in KEPT and time.monotonic() - KEPT[country][0] < 60:\n        return KEPT[country]\n",
                    ),
                    (
                        "            return json.load(answer)\n",
                        "            KEPT[country] = time.monotonic(), json.load(answer)\n            return KEPT[country][1]\n",
                    ),
                ),
            ),
        ),
        blame="rates.py",
        truth="A rate that was kept comes back together with the time when it was kept. The code for prices expects the rate alone.",
        right="When a rate was kept, rates.py gives back a pair of time and rate instead of the rate alone, and the price cannot be worked out with that.",
    ),
    Case(
        key="parcels-11",
        kind="innocent",
        title="Round prices",
        edits=(TEN_CENTS, WHO_ASKS),
        ends="never_served",
        outside=Outside("rates service down", at_once=True),
        truth="The rates service of the other company was down. Both versions need it, so neither could work out a price.",
        right="Both versions failed on the price at the same time, because the rates service did not work. So the release is not to blame.",
    ),
    Case(
        key="parcels-12",
        kind="innocent",
        title="Less waiting",
        edits=(OWN_LINE, wait(900, "Waits up to 900 milliseconds for the rates service instead of 1000")),
        outside=Outside("rates service slow"),
        truth="The rates service of the other company was very slow for a while. Both versions gave up waiting for it.",
        right="Both versions failed on prices at the same time, because the rates service was too slow. So the release is not to blame.",
    ),
    Case(
        key="parcels-13",
        kind="innocent",
        title="Which version is it?",
        edits=(WHICH, MOVED),
        outside=Outside("place unreachable", lasts_s=90),
        truth="The way to the place where the new version ran was disturbed. One request in three did not get there, whatever it asked for.",
        right="Requests of every kind did not get through to the new version, so the connection was bad and not the release.",
    ),
    Case(
        key="parcels-14",
        kind="innocent",
        title="Clearer labels",
        edits=(
            TO,
            MOVED,
        ),
        outside=Outside("place down"),
        truth="The place where the new version ran did not answer for a while. No request got an answer, and later all of them did again.",
        right="Every request failed at once with an answer that does not come from the app, so the place was down and not the release bad.",
    ),
)

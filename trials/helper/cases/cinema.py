"""Releases of a small cinema. When a page of it breaks, it only says "Internal Server Error", as most apps do."""

from . import Case, Edit, Outside

EARLY = Edit(
    "tickets.py",
    "The ticket asks people to come ten minutes early",
    (('{total:.2f} euro</p>"', '{total:.2f} euro. Please come ten minutes early.</p>"'),),
)
TWO = Edit(
    "programme.py",
    "The button has the number 2 instead of the word",
    (("Buy two tickets", "Buy 2 tickets"),),
)
BY_TIME = Edit(
    "search.py",
    "What a search finds is in order of time instead of title",
    (("ORDER BY title LIMIT", "ORDER BY starts LIMIT"),),
)
SAME_TIME = Edit(
    "db.py",
    "Films that start at the same time are in order of their title",
    (('films ORDER BY starts"', 'films ORDER BY starts, title"'),),
)
FIFTY = Edit(
    "settings.json",
    "A search shows up to 50 films instead of 20",
    (('"SEARCH_RESULTS": 20', '"SEARCH_RESULTS": 50'),),
)
HEAD = '"""Turns films into what people see."""\n'
TOP = Edit(
    "db.py",
    "Films that start at the same time are in order of their title, and the questions stand at the top of the file",
    (
        (
            "def connect() -> sqlite3.Connection:",
            'ALL_FILMS = "SELECT * FROM films ORDER BY starts, title"\nONE_FILM = "SELECT * FROM films WHERE id = ?"\n\n\ndef connect() -> sqlite3.Connection:',
        ),
        ('ask("SELECT * FROM films ORDER BY starts")', "ask(ALL_FILMS)"),
        ('ask("SELECT * FROM films WHERE id = ?", film_id)', "ask(ONE_FILM, film_id)"),
    ),
)
LINES = Edit(
    "search.py",
    "What a search finds is in order of time instead of title, and the question is easier to read",
    (
        (
            '"SELECT * FROM films WHERE title LIKE ? ORDER BY title LIMIT ?"',
            '"""SELECT * FROM films\n        WHERE title LIKE ?\n        ORDER BY starts\n        LIMIT ?"""',
        ),
    ),
)
PARTS = Edit(
    "programme.py",
    "The page of a film says that the price is for one seat, and is put together from parts",
    (
        (
            '''    return f"""<p>Today at {film["starts"]}</p>
<p>{film["price"]:.2f} euro</p>
<form method="post" action="/films/{film["id"]}/tickets"><button>Buy two tickets</button></form>"""''',
            """    parts = [
        f'<p>Today at {film["starts"]}</p>',
        f'<p>{film["price"]:.2f} euro for one seat</p>',
        f'<form method="post" action="/films/{film["id"]}/tickets"><button>Buy 2 tickets</button></form>',
    ]
    return "\\n".join(parts)""",
        ),
    ),
)
LONG_TICKET = Edit(
    "tickets.py",
    "The ticket says everything that people ask at the door",
    (
        (
            """    return f"<p>Order {order}: {seats} seats for {chosen['title']}, {total:.2f} euro</p>\"""",
            """    lines = [
        f"Order {order}",
        f"{seats} seats for {chosen['title']}",
        f"Today at {chosen['starts']}",
        f"{total:.2f} euro",
        "Please come ten minutes early.",
        "You can choose your seats at the door.",
        "Bags and coats can stay with us.",
        "Drinks are sold until the film begins.",
        "Enjoy the film.",
    ]
    return "".join(f"<p>{line}</p>" for line in lines)""",
        ),
    ),
)

CASES = (
    Case(
        key="cinema-01",
        kind="missing value",
        title="How long is the film?",
        edits=(
            EARLY,
            Edit(
                "programme.py",
                "The page of a film says how long it is",
                (
                    (
                        '<p>Today at {film["starts"]}</p>',
                        '<p>Today at {film["starts"]}, {film["minutes"] // 60} h {film["minutes"] % 60} min</p>',
                    ),
                ),
            ),
            BY_TIME,
        ),
        blame="programme.py",
        truth="For two of the ten films nobody wrote down how long they are. The new line calculates with that number for every film.",
        right="For some films the length is missing, and the new line needs it.",
    ),
    Case(
        key="cinema-02",
        kind="wrong type",
        title="What has already begun",
        edits=(
            Edit(
                "programme.py",
                "Films that have already begun are marked",
                (
                    (HEAD, f"{HEAD}\nfrom time import localtime\n"),
                    (
                        "def programme(films: list[dict]) -> str:\n",
                        "def programme(films: list[dict]) -> str:\n    now = localtime().tm_hour\n",
                    ),
                    (
                        '{f["title"]}</a></li>\' for f in films)',
                        '{f["title"]}</a>{" (has begun)" if f["starts"] < now else ""}</li>\' for f in films)',
                    ),
                ),
            ),
            TOP,
        ),
        ends="never_served",
        blame="programme.py",
        truth="The start of a film is a text like 19:30, and the hour is a number. Python cannot say which of the two is smaller.",
        right="It compares the start of a film, which is a text, with the hour, which is a number, and that does not work.",
    ),
    Case(
        key="cinema-03",
        kind="setting",
        title="Clearer tickets",
        edits=(
            EARLY,
            Edit(
                "settings.json",
                "The wait for the database is one second",
                (('"DATABASE_WAIT_MS": 1000', '"DATABASE_WAIT_MS": 1'),),
            ),
            TWO,
        ),
        blame="settings.json",
        truth="The setting is in milliseconds, so the new version waits a thousandth of a second for the database. When the other version is just selling a ticket, it gives up at once.",
        right="The wait for the database is far too short now (1 instead of 1000 milliseconds), so it gives up while the database is busy.",
    ),
    Case(
        key="cinema-04",
        kind="renamed",
        title="Tidier names",
        edits=(
            LINES,
            EARLY,
            Edit(
                "db.py",
                "The start of a film has a clearer name in the code",
                (
                    (
                        'ask("SELECT * FROM films WHERE id = ?"',
                        'ask("SELECT id, title, starts AS begins, price FROM films WHERE id = ?"',
                    ),
                ),
            ),
        ),
        ends="never_served",
        blame="db.py",
        truth="The database code now calls it “begins”, and the page of a film still looks for “starts”.",
        right="The start of a film has a new name in db.py, and the page of a film still looks for the old name.",
    ),
    Case(
        key="cinema-05",
        kind="slow",
        title="What do others say?",
        edits=(
            FIFTY,
            Edit(
                "programme.py",
                "The programme shows how many stars people gave each film",
                (
                    (
                        HEAD,
                        f"""{HEAD}
from db import ask


def stars(film_id: int) -> float:
    return ask("SELECT avg(stars) AS stars FROM reviews WHERE film_id = ?", film_id)[0]["stars"]
""",
                    ),
                    (
                        '{f["title"]}</a></li>\' for f in films)',
                        '{f["title"]}</a>, {stars(f["id"]):.1f} stars</li>\' for f in films)',
                    ),
                ),
            ),
            SAME_TIME,
        ),
        blame="programme.py",
        truth="The programme asks the database once more for each film, and each time it has to go through all the stars that people ever gave.",
        right="The stars are asked for one film after the other, a slow question to the database for each, so lists of films take long.",
    ),
    Case(
        key="cinema-06",
        kind="contract",
        title="Addresses that say what they mean",
        edits=(
            Edit(
                "app.py",
                "The address of a search has a clearer word in it",
                (
                    ("def search(q: str) -> HTMLResponse:", "def search(text: str) -> HTMLResponse:"),
                    ("programme(find(q))", "programme(find(text))"),
                ),
            ),
            BY_TIME,
            PARTS,
        ),
        ends="never_served",
        blame="app.py",
        truth="A search now needs “text” in its address. Whoever still uses “q”, as all links did, is refused.",
        right="The search now wants “text” in the address instead of “q”, so requests with “q” are refused.",
    ),
    Case(
        key="cinema-07",
        kind="never starts",
        title="Tickets for the phone",
        edits=(
            TWO,
            Edit(
                "tickets.py",
                "The ticket has a code that a phone can show",
                (
                    (
                        '"""Sells tickets."""\n\nfrom db import film, sell\n',
                        '"""Sells tickets."""\n\nimport qrcode\nfrom db import film, sell\n',
                    ),
                    (
                        "    return f\"<p>Order {order}: {seats} seats for {chosen['title']}, {total:.2f} euro</p>\"",
                        '    code = qrcode.make(f"cinema order {order}")\n    return f"<p>Order {order}: {seats} seats for {chosen[\'title\']}, {total:.2f} euro</p>{code}"',
                    ),
                ),
            ),
        ),
        ends="never_served",
        blame="tickets.py",
        truth="The new line needs a package called qrcode, and that is not installed where the app runs.",
        right="It needs the package qrcode, which is not installed there.",
    ),
    Case(
        key="cinema-08",
        kind="used up",
        title="Faster with open connections",
        edits=(
            Edit(
                "db.py",
                "Connections to the database stay open and are used again",
                (
                    ("from pathlib import Path\n", "from pathlib import Path\nfrom queue import Queue\n"),
                    (
                        "timeout=wait_s, isolation_level=None)",
                        "timeout=wait_s, isolation_level=None, check_same_thread=False)",
                    ),
                    (
                        "def ask(query: str, *values) -> list[dict]:\n    with closing(connect()) as db:\n        return [dict(row) for row in db.execute(query, values)]\n",
                        "OPEN = Queue()\nfor _ in range(60):\n    OPEN.put(connect())\n\n\ndef ask(query: str, *values) -> list[dict]:\n    db = OPEN.get()\n    return [dict(row) for row in db.execute(query, values)]\n",
                    ),
                ),
            ),
            LONG_TICKET,
        ),
        blame="db.py",
        truth="Each question to the database takes one of 60 open connections and never puts it back. After 60 questions everything waits for ever.",
        right="Connections are taken out and never put back, so after a while there is none left and everything waits.",
    ),
    Case(
        key="cinema-09",
        kind="rare",
        title="All times on one page",
        edits=(
            FIFTY,
            EARLY,
            Edit(
                "programme.py",
                "The page of a film shows every time that it is on",
                (
                    (HEAD, f"{HEAD}\nfrom db import ask\n"),
                    (
                        "def film_page(film: dict) -> str:\n",
                        "def film_page(film: dict) -> str:\n    times = ask(f\"SELECT starts FROM films WHERE title = '{film['title']}' ORDER BY starts\")\n",
                    ),
                    (
                        '<p>Today at {film["starts"]}</p>',
                        '<p>Today at {", ".join(t["starts"] for t in times)}</p>',
                    ),
                ),
            ),
        ),
        blame="programme.py",
        truth="One film is called “The Captain's Garden”. The title is pasted into the question to the database, and its apostrophe ends the text too early.",
        right="The title is put straight into the question to the database, so a title with an apostrophe (or another special sign) breaks it.",
    ),
    Case(
        key="cinema-10",
        kind="shows elsewhere",
        title="Every film that fits",
        edits=(
            Edit(
                "search.py",
                "A search ignores spaces around the words",
                (('f"%{words}%"', 'f"%{words.strip()}%"'),),
            ),
            Edit(
                "settings.json",
                "A search shows every film that fits, not only the first twenty",
                (('"SEARCH_RESULTS": 20', '"SEARCH_RESULTS": "all"'),),
            ),
            PARTS,
        ),
        ends="never_served",
        blame="settings.json",
        truth="The database needs a number there and does not know the word “all”.",
        right="The setting is the word “all” now, and the search needs a number.",
    ),
    Case(
        key="cinema-11",
        kind="innocent",
        title="Films in a better order",
        edits=(SAME_TIME, EARLY),
        outside=Outside("database locked"),
        truth="Another program had locked the database that both versions use. Until it was done, neither of them could sell a ticket.",
        right="Both versions failed at the same time, because the database that they share did not work. So the release is not to blame.",
    ),
    Case(
        key="cinema-12",
        kind="innocent",
        title="Shorter pages",
        edits=(
            Edit(
                "programme.py",
                "The price stands next to the time",
                (
                    (
                        '<p>Today at {film["starts"]}</p>\n<p>{film["price"]:.2f} euro</p>',
                        '<p>Today at {film["starts"]}, {film["price"]:.2f} euro</p>',
                    ),
                ),
            ),
            EARLY,
        ),
        outside=Outside("prices missing"),
        truth="For a while three films had no price in the database that both versions use. Both failed for these films until somebody had put the prices back.",
        right="Both versions failed for the same films at the same time, so something in the shared database was wrong and the release is not to blame.",
    ),
    Case(
        key="cinema-13",
        kind="innocent",
        title="More patience",
        edits=(
            Edit(
                "settings.json",
                "Waits up to two seconds for the database instead of one",
                (('"DATABASE_WAIT_MS": 1000', '"DATABASE_WAIT_MS": 2000'),),
            ),
            TWO,
        ),
        outside=Outside("place slow", lasts_s=90),
        truth="The place where the new version ran was slow. Every page took longer, whatever it does.",
        right="All pages got slower by about the same, so the place was slow and not the release bad.",
    ),
)

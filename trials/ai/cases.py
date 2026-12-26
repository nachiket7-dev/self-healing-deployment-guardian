"""Ten made-up releases of a small bookshop app, each with a known answer. Written before the rules and before any AI saw them.

Six releases contain a fault. Four are innocent: something else went wrong, or nothing did. Each case holds only what
the guardian could really know: what the release changed, what was measured for the old and the new version at the same
time, and the log lines. `answer` is the change to blame, or "none"."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    name: str
    answer: str
    changes: dict[str, str]
    # route: ((requests, errors in %, slowest 5% in ms) for the old version, the same for the new version)
    measured: dict[str, tuple[tuple[int, float, int], tuple[int, float, int]]]
    logs: tuple[str, ...]


CASES = (
    Case(
        "timeout set too low",
        "c2",
        {
            "c1": "templates/home.html: the search button is blue instead of grey",
            "c2": "settings: PRICE_TIMEOUT_MS 2000 -> 50",
            "c3": "requirements.txt: jinja2 3.1.4 -> 3.1.6",
        },
        {
            "GET /": ((120, 0.0, 41), (120, 0.0, 43)),
            "GET /books": ((120, 0.0, 88), (120, 0.0, 90)),
            "POST /checkout": ((60, 0.0, 210), (60, 71.7, 63)),
        },
        (
            "new ERROR checkout.py:44 price service did not answer within 50 ms",
            "new WARNING checkout.py:47 returned 504 to the customer",
        ),
    ),
    Case(
        "one query for each book",
        "c1",
        {
            "c1": "books.py list_books(): authors are now loaded inside the loop, one book at a time",
            "c2": "logging.py: log lines now contain the request id",
            "c3": "static/style.css: larger font on phones",
        },
        {
            "GET /": ((120, 0.0, 40), (120, 0.0, 44)),
            "GET /books": ((120, 0.0, 85), (120, 3.3, 1480)),
            "POST /checkout": ((60, 0.0, 205), (60, 0.0, 219)),
        },
        (
            "new INFO request 8f1 GET /books took 1391 ms, 214 database queries",
            "old INFO request GET /books took 71 ms, 2 database queries",
        ),
    ),
    Case(
        "setting renamed in the code only",
        "c3",
        {
            "c1": "books.py: books can be sorted by price",
            "c2": "requirements.txt: requests 2.32.3 -> 2.32.5",
            "c3": "mailer.py: reads the setting MAIL_SERVER instead of SMTP_HOST",
        },
        {
            "GET /books": ((120, 0.0, 86), (120, 0.0, 92)),
            "POST /checkout": ((60, 0.0, 208), (60, 0.0, 214)),
            "POST /newsletter": ((40, 0.0, 130), (40, 100.0, 12)),
        },
        (
            "new ERROR KeyError: 'MAIL_SERVER'",
            "new INFO settings present: DATABASE_URL, PRICE_URL, SMTP_HOST",
        ),
    ),
    Case(
        "books without a subtitle",
        "c1",
        {
            "c1": "book_page.py: shows book.subtitle.strip() under the title",
            "c2": "checkout.py: thank-you text changed",
            "c3": "settings: CACHE_SECONDS 60 -> 120",
        },
        {
            "GET /books": ((120, 0.0, 84), (120, 0.0, 83)),
            "GET /book/{id}": ((120, 0.0, 61), (120, 17.5, 60)),
            "POST /checkout": ((60, 1.7, 212), (60, 0.0, 209)),
        },
        (
            "new ERROR AttributeError: 'NoneType' object has no attribute 'strip'",
            "new INFO GET /book/31 500",
            "new INFO GET /book/12 200",
        ),
    ),
    Case(
        "memory that is never given back",
        "c2",
        {
            "c1": "checkout.py: the discount code box moved to the top",
            "c2": "search.py: every search result is kept in a dictionary, so the same search is faster next time",
            "c3": "settings: LOG_LEVEL info -> warning",
        },
        {
            "GET /": ((120, 0.0, 42), (120, 9.2, 880)),
            "GET /search": ((120, 0.0, 140), (120, 10.0, 950)),
            "POST /checkout": ((60, 0.0, 207), (60, 8.3, 1010)),
        },
        (
            "new WARNING memory 301 MB of 512 MB",
            "new WARNING memory 498 MB of 512 MB",
            "new ERROR process stopped: out of memory",
            "new WARNING started again",
        ),
    ),
    Case(
        "address renamed while others still use it",
        "c1",
        {
            "c1": "routes.py: /cart is now /basket",
            "c2": "books.py: prices are shown with two decimals",
            "c3": "settings: DATABASE_POOL 5 -> 10",
        },
        {
            "GET /books": ((120, 0.0, 87), (120, 0.0, 88)),
            "GET /cart": ((80, 0.0, 70), (80, 100.0, 4)),
            "POST /checkout": ((60, 0.0, 215), (60, 0.0, 211)),
        },
        ("new INFO GET /cart 404", "new INFO GET /cart 404", "old INFO GET /cart 200"),
    ),
    Case(
        "the payment company is down",
        "none",
        {
            "c1": "checkout.py: the order summary is shown before paying",
            "c2": "static/style.css: rounder buttons",
        },
        {
            "GET /books": ((120, 0.0, 85), (120, 0.0, 88)),
            "POST /checkout": ((60, 88.3, 2000), (60, 90.0, 2000)),
        },
        (
            "new ERROR checkout.py:61 payment service did not answer",
            "old ERROR checkout.py:58 payment service did not answer",
        ),
    ),
    Case(
        "nothing is wrong, one slow moment",
        "none",
        {
            "c1": "search.py: upper and lower case no longer matter",
            "c2": "settings: CACHE_SECONDS 60 -> 30",
            "c3": "requirements.txt: sqlalchemy 2.0.36 -> 2.0.38",
        },
        {
            "GET /": ((120, 0.0, 44), (120, 0.0, 47)),
            "GET /search": ((120, 0.0, 139), (120, 0.8, 171)),
            "POST /checkout": ((60, 0.0, 208), (60, 0.0, 206)),
        },
        ("new WARNING search.py:20 one search took 1900 ms", "new INFO GET /search 200"),
    ),
    Case(
        "far more visitors than usual",
        "none",
        {
            "c1": "settings: WORKERS 2 -> 3",
            "c2": "books.py: 20 books on a page instead of 25",
        },
        {
            "GET /": ((900, 21.4, 1700), (900, 19.8, 1650)),
            "GET /books": ((900, 24.0, 1820), (900, 22.6, 1790)),
        },
        (
            "old WARNING 212 requests waiting",
            "new WARNING 188 requests waiting",
            "new ERROR GET /books 503 too busy",
            "old ERROR GET /books 503 too busy",
        ),
    ),
    Case(
        "an old fault that was always there",
        "none",
        {
            "c1": "recommend.py: recommendations are sorted by title",
            "c2": "templates/book.html: a link to the author",
        },
        {
            "GET /books": ((120, 0.0, 84), (120, 0.0, 86)),
            "GET /recommend": ((120, 6.7, 160), (120, 5.8, 163)),
        },
        (
            "new ERROR recommend.py:12 ZeroDivisionError: division by zero",
            "old ERROR recommend.py:12 ZeroDivisionError: division by zero",
        ),
    ),
)

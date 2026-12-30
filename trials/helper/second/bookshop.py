"""Thirteen more releases of the bookshop that is online. When a page of it breaks, it says what the error was, in which
file and in which line."""

from cases import Case, Edit, Outside

COVER = Edit(
    "books.py",
    "Three titles are written as they stand on the cover",
    (
        ('"title": "Salt"', '"title": "Salt, and Where It Took Us"'),
        ('"title": "Orchard"', '"title": "The Orchard"'),
        ('"title": "Tides"', '"title": "Tides of the West"'),
    ),
)
PRICE_FIRST = Edit(
    "book_page.py",
    "The price stands at the top of the page of a book",
    (
        (
            '<p>by {book["author"]}</p>\n<p>{book["price"]} euro</p>',
            '<p><strong>{book["price"]} euro</strong></p>\n<p>by {book["author"]}</p>',
        ),
    ),
)
WHO = Edit(
    "app.py",
    "The list says who wrote each book",
    (('{b["title"]}</a>, {b["price"]} euro', '{b["title"]}</a> by {b["author"]}, {b["price"]} euro'),),
)
WIDER = Edit(
    "app.py",
    "Wider pages, and a footer that is easier to read",
    (("max-width:40rem", "max-width:48rem"), ("color:#666", "color:#444")),
)
PACKING = Edit(
    "checkout.py",
    "The thank-you text is friendlier",
    (("Your order is on its way.", "Thank you! We are packing your books right now."),),
)
STEPS = Edit(
    "checkout.py",
    "The thank-you page tells people what happens next",
    (
        (
            '    return "<p>Your order is on its way. This is a demo, so nothing was really bought.</p>"',
            """    steps = (
        "We pack your books today.",
        "The post brings them in two or three days.",
        "You pay when you hold them in your hands.",
        "If you do not like them, send them back within a month.",
    )
    listed = "".join(f"<li>{step}</li>" for step in steps)
    return f"<ol>{listed}</ol><p>This is a demo, so nothing was really bought.</p>\"""",
        ),
    ),
)
TOP = '"""The page of one book."""\n'
SOLD = '"""What a customer sees after buying."""\n'
THANKS = '    return "<p>Your order is on its way. This is a demo, so nothing was really bought.</p>"'
LINK = '<p><a href="../books">All books</a></p>"""'


def cached(seconds: int, why: str) -> Edit:
    return Edit("settings.json", why, (('"CACHE_SECONDS": 60', f'"CACHE_SECONDS": {seconds}'),))


CASES = (
    Case(
        key="bookshop-14",
        kind="wrong type",
        title="Something for the same price",
        edits=(
            cached(300, "Browsers keep our pages for five minutes instead of one"),
            Edit(
                "book_page.py",
                "The page of a book names others that cost about the same",
                (
                    (TOP, f"{TOP}\nfrom books import BOOKS\n"),
                    (
                        "def book_page(book: dict) -> str:\n",
                        'def book_page(book: dict) -> str:\n    similar = [b["id"] for b in BOOKS if b is not book and abs(b["price"] - book["price"]) <= 2]\n',
                    ),
                    (LINK, f'<p>For about the same price: number {{", ".join(similar)}}</p>\n{LINK}'),
                ),
            ),
            STEPS,
        ),
        ends="never_served",
        blame="book_page.py",
        truth="The numbers of the books are numbers, and only texts can be joined to one line. They have to be made into texts first.",
        right="It joins the numbers of the books to one text, and that only works with texts.",
    ),
    Case(
        key="bookshop-15",
        kind="renamed",
        title="Names that say more",
        edits=(
            Edit(
                "books.py",
                "The function that sorts the books says in its name how",
                (
                    (
                        "def all_books() -> list[dict]:\n",
                        'def books_by_title() -> list[dict]:\n    """Every book, in order of the title."""\n',
                    ),
                ),
            ),
            PACKING,
            cached(120, "Pages are kept for two minutes"),
        ),
        ends="never_served",
        blame="books.py",
        truth="The function is called books_by_title now, and app.py still looks for all_books when it starts.",
        right="The function in books.py has a new name, and app.py still asks for the old one, so the app does not start.",
    ),
    Case(
        key="bookshop-16",
        kind="slow",
        title="A present for a friend",
        edits=(
            WHO,
            Edit(
                "checkout.py",
                "The thank-you page suggests a present: six books for sixty euro",
                (
                    (
                        SOLD,
                        f'''{SOLD}
from itertools import permutations

from books import BOOKS


def present(euro: int) -> str:
    """Six books that together cost as close to this as possible."""
    best = min(permutations(BOOKS, 6), key=lambda some: abs(euro - sum(b["price"] for b in some)))
    return ", ".join(b["title"] for b in best)
''',
                    ),
                    (
                        THANKS,
                        THANKS.replace('return "', 'return f"')[:-1] + '<p>A present: {present(60)}</p>"',
                    ),
                ),
            ),
            COVER,
        ),
        blame="checkout.py",
        truth="It tries every six books in every possible order, 665,280 in all, although the order makes no difference. That takes many times as long as the whole page did before.",
        right="To find the six books it tries hundreds of thousands of combinations for every order, and that takes long.",
    ),
    Case(
        key="bookshop-17",
        kind="never starts",
        title="Pages that stay a little longer",
        edits=(
            COVER,
            Edit(
                "settings.json",
                "Pages are kept for five minutes, and the file says why",
                (
                    (
                        '{ "CACHE_SECONDS": 60 }',
                        '{\n  "CACHE_SECONDS": 300  // our prices change once a week, so this is short enough\n}',
                    ),
                ),
            ),
            WIDER,
        ),
        ends="never_served",
        blame="settings.json",
        truth="A file in this format, JSON, may not have comments. Python cannot read the settings, and the app stops at once.",
        right="The comment in settings.json is not allowed in such a file, so the settings cannot be read and the app does not start.",
    ),
    Case(
        key="bookshop-18",
        kind="used up",
        title="A code for a friend",
        edits=(
            Edit(
                "checkout.py",
                "Every order comes with a code that a friend can use",
                (
                    (
                        SOLD,
                        f'{SOLD}\nCODES = [f"FRIEND-{{number}}" for number in range(100, 130)]\n',
                    ),
                    (
                        THANKS,
                        THANKS.replace('return "', 'return f"')[:-1] + '<p>For a friend: {CODES.pop()}</p>"',
                    ),
                ),
            ),
            Edit(
                "app.py",
                "The home page tells people about the codes, and when the shop is open",
                (
                    (
                        "<p>Twelve books, all in stock.</p>",
                        "<p>Twelve books, all in stock. We are here from nine to six.</p><p>With every order you get a code for a friend.</p>",
                    ),
                ),
            ),
        ),
        blame="checkout.py",
        truth="There are thirty codes, and each order takes one away. After thirty orders none is left.",
        right="The thirty codes are used up after thirty orders, and then there is none left to take.",
    ),
    Case(
        key="bookshop-19",
        kind="rare",
        title="Or something cheaper?",
        edits=(
            STEPS,
            cached(90, "Pages are kept for a minute and a half"),
            Edit(
                "book_page.py",
                "The page of a book links to one that costs a little less",
                (
                    (TOP, f"{TOP}\nfrom books import BOOKS\n"),
                    (
                        "def book_page(book: dict) -> str:\n",
                        'def book_page(book: dict) -> str:\n    cheaper = max((b for b in BOOKS if b["price"] < book["price"]), key=lambda b: b["price"])\n',
                    ),
                    (
                        LINK,
                        f'<p>A little cheaper: <a href="{{cheaper["id"]}}">{{cheaper["title"]}}</a></p>\n{LINK}',
                    ),
                ),
            ),
        ),
        blame="book_page.py",
        truth="Nothing is cheaper than the cheapest book. For its page there is no book to choose from, and that is an error.",
        right="For the cheapest book there is no cheaper one, so its page breaks.",
    ),
    Case(
        key="bookshop-20",
        kind="missing file",
        title="News on the home page",
        edits=(
            PRICE_FIRST,
            Edit(
                "app.py",
                "The home page shows our news. They stand in a file of their own, so that everybody can change them",
                (
                    (
                        'def home() -> HTMLResponse:\n    return page("Bookshop", \'<p>Twelve books, all in stock.</p>',
                        'def home() -> HTMLResponse:\n    news = Path("news.html").read_text()\n    return page("Bookshop", news + \'<p>Twelve books, all in stock.</p>',
                    ),
                ),
            ),
        ),
        ends="never_served",
        blame="app.py",
        truth="The release has no file news.html. Somebody forgot to add it.",
        right="The file news.html is missing where the app runs, because it did not come with the release.",
    ),
    Case(
        key="bookshop-21",
        kind="never ends",
        title="Prices for people who pay in cash",
        edits=(
            Edit(
                "books.py",
                "The list shows prices that can be paid with notes of five euro",
                (
                    (
                        'def all_books() -> list[dict]:\n    return sorted(BOOKS, key=lambda b: b["title"])\n',
                        '''def in_notes(price: int) -> int:
    """The next higher price that can be paid with notes of five euro."""
    while price % 5 != 0:
        price += 5
    return price


def all_books() -> list[dict]:
    return [b | {"price": in_notes(b["price"])} for b in sorted(BOOKS, key=lambda b: b["title"])]
''',
                    ),
                ),
            ),
            STEPS,
        ),
        ends="never_served",
        blame="books.py",
        truth="It goes up in steps of five, so 12 becomes 17, 22, 27 and never a number that can be divided by five. The loop never ends.",
        right="The loop adds five each time, so it never reaches a price that can be divided by five, and it runs for ever.",
    ),
    Case(
        key="bookshop-22",
        kind="special letters",
        title="Easier to keep",
        edits=(
            cached(45, "Pages are kept for 45 seconds"),
            COVER,
            Edit(
                "app.py",
                "The thank-you page has a good name if somebody saves it",
                (
                    (
                        'def checkout() -> HTMLResponse:\n    return page("Thank you", thank_you())\n',
                        """def checkout() -> HTMLResponse:
    answer = page("Thank you", thank_you())
    answer.headers["content-disposition"] = 'inline; filename="Bookshop – your order.html"'
    return answer
""",
                    ),
                ),
            ),
        ),
        ends="never_served",
        blame="app.py",
        truth="The name has a long dash in it. The part of an answer where such a name stands, the headers, only takes simple letters and signs.",
        right="The long dash in the file name is not allowed in a header, so the thank-you page breaks.",
    ),
    Case(
        key="bookshop-23",
        kind="eats its data",
        title="Everything about a book",
        edits=(
            Edit(
                "book_page.py",
                "The page of a book shows everything that we know about it, in a table",
                (
                    (
                        'def book_page(book: dict) -> str:\n    return f"""<p>by {book["author"]}</p>\n<p>{book["price"]} euro</p>\n',
                        '''def book_page(book: dict) -> str:
    book.pop("id")  # only we need the number
    rows = "".join(f"<tr><th>{what}</th><td>{value}</td></tr>" for what, value in book.items() if value)
    return f"""<table>{rows}</table>
''',
                    ),
                ),
            ),
            WIDER,
            PACKING,
        ),
        blame="book_page.py",
        truth="It takes the number out of the one list of books that the whole app uses. After the first visit that book has no number any more, and whatever looks for it breaks.",
        right="Showing a book takes its number out of the list that all pages share, so the pages that need the number break afterwards.",
    ),
    Case(
        key="bookshop-24",
        kind="innocent",
        title="Who wrote it, and what does it cost?",
        edits=(WHO, PRICE_FIRST),
        outside=Outside("place unreachable"),
        truth="The way to the place where the new version ran was disturbed. About one request in three got lost, whatever it asked for.",
        right="Requests of every kind got no answer now and then, so the connection to that place was bad and not the release.",
    ),
    Case(
        key="bookshop-25",
        kind="innocent",
        title="What happens next?",
        edits=(STEPS, cached(30, "Pages are kept for half a minute")),
        outside=Outside("both places unreachable"),
        truth="The way to both places was disturbed for a while. Both versions lost requests of every kind.",
        right="Both versions lost requests at the same time, so the release is not to blame.",
    ),
    Case(
        key="bookshop-26",
        kind="innocent",
        title="In the order of a library",
        edits=(
            Edit(
                "books.py",
                "The list ignores “The” when it sorts the titles, as libraries do",
                (('key=lambda b: b["title"]', 'key=lambda b: b["title"].removeprefix("The ")'),),
            ),
            WIDER,
        ),
        outside=Outside("place slow", lasts_s=90),
        truth="The place where the new version ran was slow. Every page took longer, whatever it does.",
        right="All pages got slower by about the same, also those that did not change, so the place was slow and not the release bad.",
    ),
)

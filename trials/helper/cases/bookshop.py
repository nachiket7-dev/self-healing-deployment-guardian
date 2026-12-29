"""Releases of the bookshop that is online, but none of those that people can start there. When a page of it breaks, it
says what the error was, in which file and in which line."""

from . import Case, Edit, Outside

IN_STOCK = Edit(
    "book_page.py",
    "The page of a book says that it is in stock",
    (('<p>{book["price"]} euro</p>', '<p>{book["price"]} euro, in stock</p>'),),
)
HELP = Edit(
    "checkout.py",
    "The thank-you text says when the parcel leaves, and where to ask for help",
    (
        (
            '    return "<p>Your order is on its way. This is a demo, so nothing was really bought.</p>"',
            """    lines = [
        "Your order leaves our shop tomorrow.",
        "Is something wrong with it? Write to us, and we will help.",
        "This is a demo, so nothing was really bought.",
    ]
    return "".join(f"<p>{line}</p>" for line in lines)""",
        ),
    ),
)


def home(says: str, *lines: str) -> Edit:
    """A new home page, with these lines above the link to the books."""
    old = """    return page("Bookshop", '<p>Twelve books, all in stock.</p><p><a href="books">See the books</a></p>')"""
    shown = "".join(f'        "{line}",\n' for line in lines)
    link = """'<a href="books">See the books</a>'"""
    new = f"""    lines = [
{shown}        {link},
    ]
    return page("Bookshop", "".join(f"<p>{{line}}</p>" for line in lines))"""
    return Edit("app.py", says, ((old, new),))


def cached(seconds: int) -> Edit:
    says = f"Pages are cached for {seconds} seconds instead of 60"
    return Edit("settings.json", says, (('"CACHE_SECONDS": 60', f'"CACHE_SECONDS": {seconds}'),))


CASES = (
    Case(
        key="bookshop-01",
        kind="missing value",
        title="Easier to find with a search engine",
        edits=(
            HELP,
            Edit(
                "book_page.py",
                "The page of a book tells search engines what it is about",
                (
                    (
                        '"""The page of one book."""\n',
                        '"""The page of one book."""\n\nfrom html import escape\n',
                    ),
                    (
                        'return f"""<p>by {book["author"]}</p>',
                        'return f"""<meta name="description" content="{escape(book["subtitle"])}">\n<p>by {book["author"]}</p>',
                    ),
                ),
            ),
            cached(90),
        ),
        blame="book_page.py",
        truth="Four of the twelve books have no subtitle. The new line expects one for every book.",
        right="Some books have no subtitle, and the new line on the book page needs one.",
    ),
    Case(
        key="bookshop-02",
        kind="wrong type",
        title="When does it arrive?",
        edits=(
            Edit(
                "checkout.py",
                "The thank-you page says on which day the parcel arrives",
                (
                    (
                        '"""What a customer sees after buying."""\n',
                        '"""What a customer sees after buying."""\n\nfrom datetime import date\n',
                    ),
                    (
                        '    return "<p>Your order is on its way.',
                        '    arrives = date.today() + 3\n    return f"<p>Your order arrives on {arrives}.',
                    ),
                ),
            ),
            Edit(
                "books.py",
                "“Orchard” costs 9 euro instead of 8",
                (('"T. Abebe", "price": 8', '"T. Abebe", "price": 9'),),
            ),
        ),
        ends="never_served",
        blame="checkout.py",
        truth="A date and the number 3 cannot be added. Python needs to be told that it means three days.",
        right="It adds a plain number to a date, and Python cannot do that.",
    ),
    Case(
        key="bookshop-03",
        kind="setting",
        title="Minutes are easier to read",
        edits=(
            home(
                "The home page greets people and says more about the shop",
                "Welcome to our bookshop.",
                "Twelve books, all in stock.",
                "Are you looking for another one? Write to us, and we will find it.",
            ),
            Edit(
                "settings.json",
                "How long pages are cached is given in minutes",
                (('"CACHE_SECONDS": 60', '"CACHE_MINUTES": 1'),),
            ),
            Edit(
                "book_page.py",
                "The button has a friendlier text",
                (("Buy this book", "I would like this book"),),
            ),
        ),
        ends="never_served",
        blame="settings.json",
        truth="The setting got a new name, but app.py still looks for CACHE_SECONDS on every page.",
        right="The setting was renamed, and the code still looks for the old name.",
    ),
    Case(
        key="bookshop-04",
        kind="renamed",
        title="A personal thank-you",
        edits=(
            cached(45),
            Edit(
                "book_page.py",
                "The link back says how many books there are",
                (("All books</a>", "All twelve books</a>"),),
            ),
            Edit(
                "checkout.py",
                "The thank-you text can greet people by their name",
                (
                    ("def thank_you() -> str:", "def thank_you(name: str) -> str:"),
                    ('return "<p>Your order', 'return f"<p>Thank you, {name}. Your order'),
                ),
            ),
        ),
        ends="never_served",
        blame="checkout.py",
        truth="thank_you now needs a name, and app.py still calls it without one.",
        right="The function for the thank-you text now needs a name, and the code that uses it gives none.",
    ),
    Case(
        key="bookshop-05",
        kind="slow",
        title="Order numbers that nobody can guess",
        edits=(
            Edit(
                "checkout.py",
                "Every order gets a number that nobody can guess",
                (
                    (
                        '"""What a customer sees after buying."""\n',
                        '"""What a customer sees after buying."""\n\nimport os\nfrom hashlib import pbkdf2_hmac\n',
                    ),
                    (
                        '    return "<p>Your order is',
                        '    number = pbkdf2_hmac("sha256", b"order", os.urandom(16), 4_000_000).hex()[:12]\n    return f"<p>Your order {number} is',
                    ),
                ),
            ),
            home(
                "The home page says how to order",
                "Twelve books, all in stock.",
                "Choose a book and read about it on its page.",
                "Press the button there to buy it.",
                "Then we pack it and bring it to the post.",
            ),
        ),
        blame="checkout.py",
        truth="The number is worked out with four million rounds of a calculation that is slow on purpose. Every order takes that long.",
        right="Working out the order number takes very long (millions of rounds), so every order is slow.",
    ),
    Case(
        key="bookshop-06",
        kind="contract",
        title="Shorter addresses",
        edits=(
            IN_STOCK,
            Edit(
                "app.py",
                "The address of a book is shorter",
                (
                    ('@app.get("/books/{book_id}")', '@app.get("/book/{book_id}")'),
                    ('<a href="books/{b["id"]}">', '<a href="book/{b["id"]}">'),
                ),
            ),
        ),
        ends="never_served",
        blame="app.py",
        truth="The pages of the books moved from /books/ to /book/. Whoever uses an old address finds nothing.",
        right="The address of the book pages changed, so the old address is not found any more.",
    ),
    Case(
        key="bookshop-07",
        kind="never starts",
        title="A new book",
        edits=(
            Edit(
                "books.py",
                "A thirteenth book",
                (
                    (
                        '"N. Kelly", "price": 7},\n',
                        '"N. Kelly", "price": 7}\n    {"id": 13, "title": "Winter Soup", "subtitle": "For cold days", "author": "A. Novak", "price": 16},\n',
                    ),
                ),
            ),
            home(
                "The home page says that there are thirteen books, and which one is new",
                "Thirteen books, all in stock.",
                "New: Winter Soup.",
                "Every month we choose one more.",
            ),
            Edit(
                "checkout.py",
                "The thank-you text says when the parcel leaves",
                (("Your order is on its way.", "Your order leaves our shop tomorrow."),),
            ),
        ),
        ends="never_served",
        blame="books.py",
        truth="The comma between the twelfth and the thirteenth book is missing, so Python cannot read the file.",
        right="A comma is missing in the list of books (a typing mistake), so Python cannot read that file.",
    ),
    Case(
        key="bookshop-08",
        kind="used up",
        title="No more than ten orders at a time",
        edits=(
            cached(90),
            Edit(
                "checkout.py",
                "No more than ten orders are packed at the same time",
                (
                    (
                        '"""What a customer sees after buying."""\n',
                        '"""What a customer sees after buying."""\n\nfrom threading import Semaphore\n\nPACKING = Semaphore(10)\n',
                    ),
                    ("def thank_you() -> str:\n", "def thank_you() -> str:\n    PACKING.acquire()\n"),
                ),
            ),
        ),
        blame="checkout.py",
        truth="Each order takes one of ten places and never gives it back. After ten orders every further one waits for ever.",
        right="The places for orders are taken and never given back, so after ten orders the next ones wait for ever.",
    ),
    Case(
        key="bookshop-09",
        kind="rare",
        title="One book leads to the next",
        edits=(
            Edit(
                "books.py",
                "Four books are cheaper",
                (
                    ('"J. Ferreira", "price": 9', '"J. Ferreira", "price": 8'),
                    ('"P. Nair", "price": 15', '"P. Nair", "price": 13'),
                    ('"R. Moreau", "price": 14', '"R. Moreau", "price": 12'),
                    ('"C. Rossi", "price": 13', '"C. Rossi", "price": 11'),
                ),
            ),
            cached(75),
            Edit(
                "book_page.py",
                "The page of a book links to the next one",
                (
                    (
                        '"""The page of one book."""\n',
                        '"""The page of one book."""\n\nfrom books import find\n',
                    ),
                    (
                        "def book_page(book: dict) -> str:\n",
                        'def book_page(book: dict) -> str:\n    following = find(book["id"] + 1)\n',
                    ),
                    (
                        '<p><a href="../books">All books</a></p>"""',
                        '<p><a href="{following["id"]}">Next: {following["title"]}</a></p>\n<p><a href="../books">All books</a></p>"""',
                    ),
                ),
            ),
        ),
        blame="book_page.py",
        truth="The last book has no next one. Its page looks for one all the same and breaks.",
        right="The last book has no next book, and the new line expects one.",
    ),
    Case(
        key="bookshop-10",
        kind="shows elsewhere",
        title="Two new editions",
        edits=(
            Edit(
                "books.py",
                "“Small Gardens” and “Orchard” are new editions with two authors each",
                (
                    ('"author": "P. Nair"', '"authors": ["P. Nair", "K. Lund"]'),
                    ('"author": "T. Abebe"', '"authors": ["T. Abebe", "S. Berg"]'),
                ),
            ),
            Edit(
                "book_page.py",
                "The button has a friendlier text",
                (("Buy this book", "I would like this book"),),
            ),
        ),
        blame="books.py",
        truth="These two books have “authors” now and no “author”. The page of a book still asks for “author”.",
        right="Two books in books.py have “authors” instead of “author” now, and the page still looks for “author”.",
    ),
    Case(
        key="bookshop-11",
        kind="innocent",
        title="Spring prices",
        edits=(
            Edit(
                "books.py",
                "Three books are cheaper",
                (
                    ('"L. Brandt", "price": 18', '"L. Brandt", "price": 16'),
                    ('"S. Haugen", "price": 22', '"S. Haugen", "price": 20'),
                    ('"H. Tanaka", "price": 19', '"H. Tanaka", "price": 17'),
                ),
            ),
            Edit(
                "app.py",
                "The home page says so",
                (("all in stock.</p>", "all in stock. Three of them are cheaper now.</p>"),),
            ),
        ),
        outside=Outside("place down"),
        truth="The place where the new version ran did not answer for a while. No page could be reached, and later all of them worked again.",
        right="Every page failed at once with an answer that does not come from the app, so the place was down and not the release bad.",
    ),
    Case(
        key="bookshop-12",
        kind="innocent",
        title="Fresher pages",
        edits=(cached(20), IN_STOCK),
        outside=Outside("place slow", lasts_s=90),
        truth="The place where the new version ran was slow. Every page took longer, also those that the release did not touch.",
        right="All pages got slower by about the same, also those that did not change, so the place was slow and not the release bad.",
    ),
    Case(
        key="bookshop-13",
        kind="innocent",
        title="Newest books first",
        edits=(
            Edit(
                "books.py",
                "The newest books are at the top of the list",
                (('key=lambda b: b["title"]', 'key=lambda b: -b["id"]'),),
            ),
            Edit(
                "checkout.py",
                "The thank-you text says when the parcel leaves",
                (("Your order is on its way.", "Your order leaves our shop tomorrow."),),
            ),
        ),
        outside=Outside("both places slow"),
        truth="Both places were slow for a while, so both versions were.",
        right="Both versions got slow at the same time, so the release is not to blame.",
    ),
)

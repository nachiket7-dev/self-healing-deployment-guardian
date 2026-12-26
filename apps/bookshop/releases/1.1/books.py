"""The books. A third of them have no subtitle."""

BOOKS = [
    {"id": 1, "title": "The Quiet Harbour", "subtitle": "A novel", "author": "M. Okafor", "price": 12},
    {"id": 2, "title": "Bread at Home", "subtitle": "Forty simple loaves", "author": "L. Brandt", "price": 18},
    {"id": 3, "title": "Night Trains", "subtitle": None, "author": "J. Ferreira", "price": 9},
    {"id": 4, "title": "Small Gardens", "subtitle": "Growing food on a balcony", "author": "P. Nair", "price": 15},
    {"id": 5, "title": "The Clockmaker", "subtitle": "A novel", "author": "E. Lindqvist", "price": 11},
    {"id": 6, "title": "Salt", "subtitle": None, "author": "R. Moreau", "price": 14},
    {"id": 7, "title": "First Steps in Chess", "subtitle": "For all ages", "author": "D. Ivanov", "price": 10},
    {"id": 8, "title": "Maps of the North", "subtitle": "Travels in winter", "author": "S. Haugen", "price": 22},
    {"id": 9, "title": "Orchard", "subtitle": None, "author": "T. Abebe", "price": 8},
    {"id": 10, "title": "The Long Letter", "subtitle": "A novel", "author": "C. Rossi", "price": 13},
    {"id": 11, "title": "Bicycle Repair", "subtitle": "With 200 drawings", "author": "H. Tanaka", "price": 19},
    {"id": 12, "title": "Tides", "subtitle": None, "author": "N. Kelly", "price": 7},
]


def all_books() -> list[dict]:
    return sorted(BOOKS, key=lambda b: b["price"])


def find(book_id: int) -> dict | None:
    return next((b for b in BOOKS if b["id"] == book_id), None)

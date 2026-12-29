"""The parcels that are on their way."""

PARCELS = [
    {"number": 1, "name": "Ana Costa", "street": "Rua Nova 12", "town": "1200-370 Lisboa", "country": "PT", "phone": "21 555 0142", "kg": 2.0},
    {"number": 2, "name": "Ben Fischer", "street": "Am Markt 3", "town": "04109 Leipzig", "country": "DE", "phone": "341 555 010", "kg": 0.8},
    {"number": 3, "name": "Chloe Martin", "street": "Boulevard du Faubourg Saint Honore", "town": "75011 Paris", "country": "FR", "phone": None, "kg": 5.5},
    {"number": 4, "name": "Dag Solberg", "street": "Storgata 41", "town": "0182 Oslo", "country": "NO", "phone": "22 55 50 11", "kg": 1.2},
    {"number": 5, "name": "Elif Kaya", "street": "Lindenweg 7", "town": "3007 Bern", "country": "CH", "phone": "31 555 01 77", "kg": 3.1},
    {"number": 6, "name": "Finn Larsen", "street": "Havnegade 5", "town": "8000 Aarhus", "country": "DK", "phone": None, "kg": 0.4},
    {"number": 7, "name": "Greta Nowak", "street": "Dluga 22", "town": "80-831 Gdansk", "country": "PL", "phone": "58 555 01 20", "kg": 7.9},
    {"number": 8, "name": "Hugo Peeters", "street": "Kerkstraat 18", "town": "2000 Antwerpen", "country": "BE", "phone": "3 555 01 63", "kg": 2.6},
    {"number": 9, "name": "Ines Vidal", "street": "Carrer Major 30", "town": "25007 Lleida", "country": "ES", "phone": "973 555 018", "kg": 4.0},
    {"number": 10, "name": "Jonas Weber", "street": "Ringstrasse 9", "town": "1010 Wien", "country": "AT", "phone": None, "kg": 1.0},
]
waiting: list[int] = []


def all_parcels() -> list[dict]:
    return PARCELS


def find(number: int) -> dict | None:
    return next((p for p in PARCELS if p["number"] == number), None)


def add() -> int:
    """Takes a new parcel. It gets a number now, and an address when it is picked up."""
    waiting.append(1000 + len(waiting))
    return waiting[-1]

"""The trails, and how long they take."""

TRAILS = [
    {"id": 1, "name": "Mill Path", "region": "north", "km": 7.5, "climb_m": 180, "season": "April to October"},
    {"id": 2, "name": "Höhenweg", "region": "high", "km": 14.0, "climb_m": 950, "season": "June to September"},
    {"id": 3, "name": "Three Bridges", "region": "south", "km": 9.2, "climb_m": 240, "season": "all year"},
    {"id": 4, "name": "Orchard Walk", "region": "valley", "km": 4.8, "climb_m": 60, "season": "all year"},
    {"id": 5, "name": "Dolina Pięciu Stawów", "region": "high", "km": 11.3, "climb_m": 780, "season": "June to October"},
    {"id": 6, "name": "Lake Round", "region": "south", "km": 6.0, "climb_m": 0, "season": "all year"},
    {"id": 7, "name": "Sentier des Crêtes", "region": "high", "km": 12.4, "climb_m": 860, "season": "July to September"},
    {"id": 8, "name": "Old Railway", "region": "north", "km": 10.0, "climb_m": 90, "season": "all year"},
    {"id": 9, "name": "Vineyard Loop", "region": "valley", "km": 5.5, "climb_m": 150, "season": "March to November"},
    {"id": 10, "name": "Fox Hill", "region": "north", "km": 8.1, "climb_m": 310, "season": "April to November"},
]


def find(trail_id: int) -> dict | None:
    return next((t for t in TRAILS if t["id"] == trail_id), None)


def hours(trail: dict) -> float:
    """An hour for every 4 km, and one more for every 400 m up."""
    return trail["km"] / 4 + trail["climb_m"] / 400


def that_fit(most: float) -> list[dict]:
    """The trails that somebody can do in this time."""
    return [t for t in TRAILS if hours(t) <= most]

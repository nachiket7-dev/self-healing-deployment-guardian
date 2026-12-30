"""The stations, and the bikes that stand there."""

from database import rows


def all_stations() -> list[dict]:
    return rows("SELECT id, name, places FROM stations ORDER BY name")


def bikes_at(station_id: int) -> list[dict]:
    return rows("SELECT id, battery FROM bikes WHERE station_id = ? ORDER BY battery DESC", station_id)


def station(station_id: int) -> dict | None:
    found = rows("SELECT id, name, places FROM stations WHERE id = ?", station_id)
    if not found:
        return None
    bikes = bikes_at(station_id)
    return {**found[0], "bikes": bikes, "free": found[0]["places"] - len(bikes)}

"""Starts a ride."""

from database import add
from stations import bikes_at


def start(station_id: int, rider_id: int) -> dict:
    """The rider gets the bike with the fullest battery. The minutes are written down when the ride ends."""
    bike = bikes_at(station_id)[0]
    number = add("INSERT INTO rides (rider_id, bike_id) VALUES (?, ?)", rider_id, bike["id"])
    return {"ride": number, "bike": bike["id"]}

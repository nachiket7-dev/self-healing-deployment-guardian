"""What a rider has done so far, and what that costs."""

from database import SETTINGS, rows
from prices import price


def account(rider_id: int) -> dict:
    [rider] = rows("SELECT id, name, plan FROM riders WHERE id = ?", rider_id)
    last = rows(
        "SELECT minutes FROM rides WHERE rider_id = ? AND minutes IS NOT NULL ORDER BY id DESC LIMIT ?",
        rider_id,
        SETTINGS["RIDES_SHOWN"],
    )
    cost = sum(price(rider["plan"], ride["minutes"]) for ride in last)
    return {"name": rider["name"], "plan": rider["plan"], "rides": len(last), "euro": round(cost, 2)}

"""What a ride costs. It depends on the plan of the rider."""

PLANS = {
    "single": {"start": 1.0, "minute": 0.2},
    "student": {"start": 0.0, "minute": 0.1},
    "year": {"start": 0.0, "minute": 0.05},
}


def price(plan: str, minutes: int) -> float:
    rates = PLANS[plan]
    return rates["start"] + minutes * rates["minute"]

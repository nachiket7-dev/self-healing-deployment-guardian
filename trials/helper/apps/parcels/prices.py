"""Works out what a parcel costs."""

from rates import rate


def price(kg: float, country: str) -> float:
    now = rate(country)
    return round(float(now["start"]) + kg * float(now["each_kg"]), 2)

"""Turns trails and weather into what people see."""

from trails import hours


def listing(trails: list[dict]) -> str:
    rows = "".join(f'<li><a href="/trails/{t["id"]}">{t["name"]}</a>, {t["km"]:g} km</li>' for t in trails)
    return f"<ul>{rows}</ul>"


def trail_page(trail: dict) -> str:
    return f"""<p>{trail["km"]:g} km, {trail["climb_m"]} m up, about {hours(trail):.1f} hours</p>
<p>Open: {trail["season"]}</p>
<p><a href="/trails/{trail["id"]}/weather">How is the weather there?</a></p>"""


def weather_page(now: dict) -> str:
    return f"<p>{now['sky']}, {now['degrees']} degrees</p>"

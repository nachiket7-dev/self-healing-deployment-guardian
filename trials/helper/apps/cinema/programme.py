"""Turns films into what people see."""


def programme(films: list[dict]) -> str:
    rows = "".join(f'<li>{f["starts"]} <a href="/films/{f["id"]}">{f["title"]}</a></li>' for f in films)
    return f"<ul>{rows}</ul>"


def film_page(film: dict) -> str:
    return f"""<p>Today at {film["starts"]}</p>
<p>{film["price"]:.2f} euro</p>
<form method="post" action="/films/{film["id"]}/tickets"><button>Buy two tickets</button></form>"""

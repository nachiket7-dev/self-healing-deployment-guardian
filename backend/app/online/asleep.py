"""What a visitor sees while the shop cannot answer. While it only wakes up, the page looks again by itself.

It stops after a while: a tab that somebody forgot would keep three free services awake for ever."""

from __future__ import annotations

from html import escape

from fastapi import Request, Response
from fastapi.responses import HTMLResponse, JSONResponse

WAKING = "Still waking up. Try again in half a minute."
EVERY_S, LOOKS = 5, 36  # three minutes in all; it takes about half a minute
STYLE = (
    "body{font:18px/1.6 system-ui;max-width:40rem;margin:3rem auto;padding:0 1rem;color-scheme:light dark}"
)


def closed(request: Request, why: str | None = None) -> Response:
    """`why` is given if waiting does not help."""
    if "text/html" not in request.headers.get("accept", ""):  # a program
        return JSONResponse({"detail": why or WAKING}, 503, None if why else {"Retry-After": "30"})
    if why:
        return _page("The bookshop is closed", escape(why))
    looked = request.query_params.get("looked", "0")
    looked = int(looked) if looked.isdecimal() and len(looked) < 4 else 0
    if request.method != "GET":  # looking again would send the same order once more, as something else
        text = 'Your order was not sent, because the bookshop is still asleep. <a href="./">Back to the bookshop</a>'
        return _page("The bookshop is waking up", text)
    if looked >= LOOKS:
        text = (
            'This takes much longer than usual, so this page has stopped looking. <a href="?">Look again</a>'
        )
        return _page("The bookshop is still asleep", text)
    text = (
        "It runs on a free server that falls asleep when nobody visits. Waking up takes about half a minute. "
    )
    text += "This page looks again by itself."
    return _page("The bookshop is waking up", text, f"{EVERY_S};url=?looked={looked + 1}")


def _page(title: str, text: str, refresh: str = "") -> HTMLResponse:
    again = f'<meta http-equiv="refresh" content="{refresh}">' if refresh else ""
    html = f"""<!doctype html><html lang="en"><meta name="viewport" content="width=device-width">{again}
<title>{title}</title><style>{STYLE}</style><h1>{title}</h1><p>{text}</p></html>"""
    return HTMLResponse(
        html, 503, {"Cache-Control": "no-store"} | ({"Retry-After": str(EVERY_S)} if refresh else {})
    )

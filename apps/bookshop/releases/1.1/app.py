"""A small bookshop. It stores nothing, so any version of it can be replaced at any time."""

import json
import os
import time
import traceback
from pathlib import Path

from book_page import book_page
from books import all_books, find
from checkout import thank_you
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, PlainTextResponse

VERSION = os.environ["VERSION"]
SETTINGS = json.loads(Path(__file__).with_name("settings.json").read_text())
STARTED = time.monotonic()

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def page(title: str, body: str) -> HTMLResponse:
    style = "body{font:18px/1.6 system-ui;max-width:40rem;margin:3rem auto;padding:0 1rem}footer{margin-top:3rem;color:#666}"
    html = f"""<!doctype html><html lang="en"><meta name="viewport" content="width=device-width"><title>{title}</title>
<style>{style}</style><h1>{title}</h1>{body}<footer>Bookshop, version {VERSION}</footer></html>"""
    return HTMLResponse(html, headers={"cache-control": f"max-age={SETTINGS['CACHE_SECONDS']}"})


@app.middleware("http")
async def show_version(request: Request, call_next):
    response = await call_next(request)
    response.headers["x-version"] = VERSION
    return response


@app.exception_handler(Exception)
async def failed(_: Request, err: Exception) -> PlainTextResponse:
    """Say what went wrong and where, so the guardian can record it."""
    last = traceback.extract_tb(err.__traceback__)[-1]
    where = f"{Path(last.filename).name}, line {last.lineno}"
    return PlainTextResponse(f"{type(err).__name__}: {str(err)[:90]} ({where})", 500, {"x-version": VERSION})


@app.get("/health")
def health() -> dict:
    return {"version": VERSION, "up_s": round(time.monotonic() - STARTED, 1)}


@app.get("/")
def home() -> HTMLResponse:
    return page("Bookshop", '<p>Twelve books, all in stock. The cheapest come first.</p><p><a href="books">See the books</a></p>')


@app.get("/books")
def books() -> HTMLResponse:
    rows = "".join(f'<li><a href="books/{b["id"]}">{b["title"]}</a>, {b["price"]} euro</li>' for b in all_books())
    return page("Our books", f"<ul>{rows}</ul>")


@app.get("/books/{book_id}")
def book(book_id: int) -> HTMLResponse:
    found = find(book_id)
    if found is None:
        return HTMLResponse("No such book", 404)
    return page(found["title"], book_page(found))


@app.post("/checkout")
def checkout() -> HTMLResponse:
    return page("Thank you", thank_you())

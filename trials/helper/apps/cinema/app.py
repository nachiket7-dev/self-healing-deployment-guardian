"""A small cinema: what is on, a page for each film, a search, and tickets."""

import os
import time

from db import film, films
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from programme import film_page, programme
from search import find
from tickets import buy

VERSION = os.environ["VERSION"]
STARTED = time.monotonic()

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(f'<!doctype html><html lang="en"><title>{title}</title><h1>{title}</h1>{body}</html>')


@app.middleware("http")
async def show_version(request: Request, call_next):
    response = await call_next(request)
    response.headers["x-version"] = VERSION
    return response


@app.get("/health")
def health() -> dict:
    return {"version": VERSION, "up_s": round(time.monotonic() - STARTED, 1)}


@app.get("/")
def home() -> HTMLResponse:
    return page("On today", programme(films()))


@app.get("/films/{film_id}")
def one_film(film_id: int) -> HTMLResponse:
    found = film(film_id)
    if found is None:
        return HTMLResponse("No such film", 404)
    return page(found["title"], film_page(found))


@app.get("/search")
def search(q: str) -> HTMLResponse:
    return page("What we found", programme(find(q)))


@app.post("/films/{film_id}/tickets")
def tickets(film_id: int) -> HTMLResponse:
    return page("Your tickets", buy(film_id, 2))

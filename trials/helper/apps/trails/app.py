"""A guide to hiking trails: which there are, how long they take, the weather there, and what others report."""

import os
import time

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from pages import listing, trail_page, weather_page
from reports import report
from trails import TRAILS, find, that_fit
from weather import now_in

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
    return page("All trails", listing(TRAILS))


@app.get("/trails/{trail_id}")
def one_trail(trail_id: int) -> HTMLResponse:
    trail = find(trail_id)
    if trail is None:
        return HTMLResponse("No such trail", 404)
    return page(trail["name"], trail_page(trail))


@app.get("/trails/{trail_id}/weather")
def weather(trail_id: int) -> HTMLResponse:
    trail = find(trail_id)
    return page(f"The weather at {trail['name']}", weather_page(now_in(trail["region"])))


@app.get("/plan")
def plan(hours: float) -> HTMLResponse:
    return page(f"What fits into {hours:g} hours", listing(that_fit(hours)))


@app.post("/trails/{trail_id}/reports")
def new_report(trail_id: int) -> HTMLResponse:
    return page("Thank you", report(find(trail_id)))

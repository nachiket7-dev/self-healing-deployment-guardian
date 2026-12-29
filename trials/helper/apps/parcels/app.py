"""An API for sending parcels: what is on its way, labels to print, and what it costs."""

import os
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from labels import label
from parcels import add, all_parcels, find
from prices import price

VERSION = os.environ["VERSION"]
STARTED = time.monotonic()

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def show_version(request: Request, call_next):
    response = await call_next(request)
    response.headers["x-version"] = VERSION
    return response


@app.exception_handler(Exception)
async def failed(_: Request, err: Exception) -> JSONResponse:
    return JSONResponse({"error": f"{type(err).__name__}: {err}"}, 500, {"x-version": VERSION})


@app.get("/health")
def health() -> dict:
    return {"version": VERSION, "up_s": round(time.monotonic() - STARTED, 1)}


@app.get("/")
def home() -> dict:
    return {"parcels": len(all_parcels())}


@app.get("/parcels/{number}")
def one_parcel(number: int) -> JSONResponse:
    found = find(number)
    return JSONResponse(found) if found else JSONResponse({"error": "No such parcel"}, 404)


@app.get("/parcels/{number}/label")
def print_label(number: int) -> dict:
    return {"label": label(find(number))}


@app.get("/price")
def cost(kg: float, to: str) -> dict:
    return {"euro": price(kg, to)}


@app.post("/parcels")
def send() -> dict:
    return {"number": add()}

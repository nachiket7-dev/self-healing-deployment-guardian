"""An API for renting bikes: where they stand, what a rider has done so far, and starting a ride."""

import os
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from riders import account
from rides import start
from stations import all_stations, station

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
def home() -> JSONResponse:
    return JSONResponse({"stations": all_stations()})


@app.get("/stations/{station_id}")
def one_station(station_id: int) -> JSONResponse:
    found = station(station_id)
    return JSONResponse(found) if found else JSONResponse({"error": "No such station"}, 404)


@app.get("/riders/{rider_id}")
def one_rider(rider_id: int) -> JSONResponse:
    return JSONResponse(account(rider_id))


@app.post("/stations/{station_id}/rides")
def start_ride(station_id: int) -> JSONResponse:
    return JSONResponse(start(station_id, rider_id=1))

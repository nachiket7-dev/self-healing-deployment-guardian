"""The tiny app that is deployed in the Render trial. Its version is baked into the image."""

import os
import random
import time

from fastapi import FastAPI, Response

VERSION = os.environ["VERSION"]
STARTED = time.monotonic()

if VERSION == "never-starts":
    raise SystemExit("This version is meant to fail: it stops before it opens a port.")

app = FastAPI()


@app.get("/health")
def health() -> dict:
    return {"version": VERSION, "up_s": round(time.monotonic() - STARTED, 1)}


@app.get("/books")
def books(response: Response) -> dict:
    response.headers["x-version"] = VERSION
    if VERSION == "broken" and random.random() < 0.3:
        response.status_code = 500
        return {"error": "This version fails 3 requests in 10 on purpose."}
    return {"books": [{"id": i, "title": f"Book {i}", "price": 5 + i % 7} for i in range(5)]}

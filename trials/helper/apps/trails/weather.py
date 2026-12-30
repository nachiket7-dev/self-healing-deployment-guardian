"""Asks the weather service. Another company runs it, and it takes its time."""

import json
import os
from pathlib import Path
from urllib.request import urlopen

SETTINGS = json.loads(Path(__file__).with_name("settings.json").read_text())


def now_in(region: str) -> dict:
    address = os.environ["WEATHER_URL"] + SETTINGS["WEATHER_PATH"].format(region=region)
    with urlopen(address, timeout=SETTINGS["WEATHER_WAIT_S"]) as answer:
        return json.load(answer)

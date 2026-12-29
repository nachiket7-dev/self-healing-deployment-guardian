"""Asks the rates service what sending costs today. Another company runs that service."""

import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

SETTINGS = json.loads(Path(__file__).with_name("settings.json").read_text())


class NoRates(Exception):
    """The rates service gave nothing that can be used."""


def rate(country: str) -> dict:
    wait_ms = SETTINGS["RATES_WAIT_MS"]
    asked = Request(f"{os.environ['RATES_URL']}{SETTINGS['RATES_PATH']}/{country}")
    try:
        with urlopen(asked, timeout=wait_ms / 1000) as answer:
            return json.load(answer)
    except HTTPError as err:
        raise NoRates(f"the rates service answered {err.code}") from None
    except OSError:
        raise NoRates(f"the rates service did not answer within {wait_ms} ms") from None

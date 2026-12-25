"""The process a live run happens in.

A live run measures real latencies, so it cannot share a process with the API: an evaluation running
beside it made a healthy release five times slower and lost two thirds of its requests. The worker only
measures and reports. The API process saves what it sends (see jobs.py).
"""

from __future__ import annotations

import asyncio
import signal
from multiprocessing.connection import Connection

from ..sim.scenarios import Scenario
from .harness import run_live


def run(pipe: Connection, scenario: Scenario, seed: int, time_scale: float, use_anomaly: bool) -> None:
    """Send ("window", result so far) after each window, then ("finished", None) or ("failed", why)."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C reaches the API too, which then stops this process
    try:
        asyncio.run(
            run_live(
                scenario,
                seed,
                time_scale=time_scale,
                use_anomaly=use_anomaly,
                on_window=lambda result: pipe.send(("window", result)),
            )
        )
        pipe.send(("finished", None))
    except BrokenPipeError:  # the API is gone, so nobody is listening
        pass
    except Exception as err:
        pipe.send(("failed", f"{type(err).__name__}: {err}"))

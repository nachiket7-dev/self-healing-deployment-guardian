"""Starts live runs in the background, one at a time, and saves each window as it arrives."""

from __future__ import annotations

import multiprocessing
import threading
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess

from ..db import Database
from ..domain.policy import PolicyConfig
from ..orm import RunRow
from ..services import end_run, save_progress, start_run
from ..sim.scenarios import Scenario
from . import worker


class LiveBusy(Exception):
    pass


class LiveJobs:
    def __init__(self, db: Database, time_scale: float):
        self.db = db
        self.time_scale = time_scale
        self._lock = threading.Lock()
        self._run_id: int | None = None  # the run going now, if any
        self._process: BaseProcess | None = None
        self._saver: threading.Thread | None = None
        self._stopping = False

    def ensure_idle(self) -> None:
        if self._run_id is not None:
            raise LiveBusy(
                f"A live run is going (run {self._run_id}). Wait for it to finish, then try again."
            )

    def start(self, scenario: Scenario, seed: int, *, use_anomaly: bool = True) -> RunRow:
        with self._lock:
            self.ensure_idle()
            with self.db.session() as session:
                cfg = PolicyConfig().scaled(self.time_scale)
                row = start_run(session, scenario, seed, cfg, self.time_scale)
            ours, theirs = multiprocessing.get_context("spawn").Pipe(duplex=False)
            self._process = multiprocessing.get_context("spawn").Process(
                target=worker.run,
                args=(theirs, scenario, seed, self.time_scale, use_anomaly),
                daemon=True,  # never outlives the API
            )
            self._process.start()
            theirs.close()  # so that reading ends when the worker does
            self._run_id = row.id
            self._saver = threading.Thread(target=self._save, args=(row.id, ours), daemon=True)
            self._saver.start()
            return row

    def _save(self, run_id: int, pipe: Connection) -> None:
        status, error = "failed", "The live run stopped unexpectedly."
        try:
            while True:
                kind, value = pipe.recv()
                if kind != "window":
                    status, error = kind, value
                    break
                with self.db.session() as session:
                    save_progress(session, run_id, value)
        except EOFError:  # the worker ended without saying why, unless we ended it
            if self._stopping:
                status, error = "interrupted", None
        finally:
            with self.db.session() as session:
                end_run(session, run_id, status, error)
            self._run_id = None

    def stop(self) -> None:
        """Called when the API shuts down. A run that was going is saved as interrupted."""
        self._stopping = True
        if self._run_id is not None and self._process and self._saver:
            self._process.terminate()
            self._saver.join(timeout=5)

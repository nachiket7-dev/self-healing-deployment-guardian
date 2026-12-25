from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    database_url: str = f"sqlite:///{BACKEND_ROOT / 'data' / 'guardian.db'}"
    live_time_scale: float = 0.2  # a live run started in the browser: 0.2 makes a 5 s window last 1 s
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")

    @classmethod
    def from_env(cls) -> Settings:
        d = cls()
        return cls(
            database_url=os.getenv("GUARDIAN_DATABASE_URL", d.database_url),
            live_time_scale=float(os.getenv("GUARDIAN_LIVE_TIME_SCALE", d.live_time_scale)),
            cors_origins=tuple(os.getenv("GUARDIAN_CORS_ORIGINS", ",".join(d.cors_origins)).split(",")),
        )

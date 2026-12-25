from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    database_url: str = f"sqlite:///{BACKEND_ROOT / 'data' / 'guardian.db'}"
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")

    @classmethod
    def from_env(cls) -> Settings:
        d = cls()
        return cls(
            database_url=os.getenv("GUARDIAN_DATABASE_URL", d.database_url),
            cors_origins=tuple(os.getenv("GUARDIAN_CORS_ORIGINS", ",".join(d.cors_origins)).split(",")),
        )

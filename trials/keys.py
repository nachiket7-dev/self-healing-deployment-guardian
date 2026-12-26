"""The keys for the trials live in .env at the top of the project, which git ignores.

python3 trials/keys.py          # make the file, or say what is still missing. Never prints a key."""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / ".env"
NAMES = {
    "GUARDIAN_KEY": "made here; paste the same value into Render when it asks",
    "GUARDIAN_URL": "the address Render gives guardian-trial, like https://guardian-trial.onrender.com",
    "CLOUDFLARE_ACCOUNT_ID": "from the Workers AI page, under Use REST API",
    "CLOUDFLARE_API_TOKEN": "made on the same page",
}


def load() -> dict[str, str]:
    lines = FILE.read_text().splitlines() if FILE.exists() else []
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.lstrip().startswith("#"))
    return {name.strip(): value.strip().strip("\"'") for name, value in pairs}


def read_keys(*names: str) -> dict[str, str]:
    keys = {name: os.getenv(name) or load().get(name, "") for name in names}
    if missing := [name for name, value in keys.items() if not value]:
        sys.exit(f"Still empty in .env: {', '.join(missing)}. Run: python3 trials/keys.py")
    return keys


def main() -> None:
    if not FILE.exists():
        FILE.touch(mode=0o600)
    have, added = load(), []
    for name, help_text in NAMES.items():
        if name not in have:
            added += [
                f"# {help_text}",
                f"{name}={secrets.token_urlsafe(32) if name == 'GUARDIAN_KEY' else ''}",
            ]
    if added:
        before = FILE.read_text()
        FILE.write_text(
            before + ("\n" if before and not before.endswith("\n") else "") + "\n".join(added) + "\n"
        )
    have = load()
    for name, help_text in NAMES.items():
        print(f"{'ready  ' if have[name] else 'missing'}  {name}" + ("" if have[name] else f": {help_text}"))


if __name__ == "__main__":
    main()

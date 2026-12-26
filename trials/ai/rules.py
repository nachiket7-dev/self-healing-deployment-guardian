"""The simple rules the AI has to match: no AI, about 40 lines. Written once from the idea, not tuned until it won.

1. A route is only the release's fault if the new version is clearly worse there than the old one.
2. If no route is worse, blame nothing.
3. Otherwise blame the change that shares the most words with the worst route and the new version's log lines."""

from __future__ import annotations

import re

from cases import Case

COMMON = set(
    "get post new old error warning info the and for from with now not did was are has had http settings".split()
)
SLOWER, FLOOR_MS, MORE_ERRORS = 2.0, 100, 5.0  # twice as slow and 100 ms slower, or 5 points more errors


def worse_by(old: tuple[int, float, int], new: tuple[int, float, int]) -> float:
    """How much worse the new version is on one route. 0 means not worse."""
    errors = new[1] - old[1]
    slower = new[2] - old[2] if new[2] > SLOWER * old[2] else 0
    return max(errors if errors >= MORE_ERRORS else 0, slower / 20 if slower >= FLOOR_MS else 0)


def words(text: str) -> set[str]:
    parts = re.findall(r"[a-z]+", text.replace("_", " ").lower())
    return {p.rstrip("s") for p in parts if len(p) > 2} - COMMON


def decide(case: Case) -> str:
    worse = {route: worse_by(old, new) for route, (old, new) in case.measured.items()}
    if not any(worse.values()):
        return "none"
    worst = max(worse, key=worse.get)
    new_logs = [line for line in case.logs if line.startswith("new")]
    clues = words(worst) | words(" ".join(new_logs))
    score = {change: len(words(text) & clues) for change, text in case.changes.items()}
    best = max(score.values())
    leaders = [change for change, n in score.items() if n == best]
    return leaders[0] if best and len(leaders) == 1 else "not sure"

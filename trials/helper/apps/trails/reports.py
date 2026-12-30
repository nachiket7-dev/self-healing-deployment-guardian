"""What hikers report from a trail. The last reports are kept until the app is started again."""

from collections import deque

LAST = deque(maxlen=50)


def report(trail: dict) -> str:
    LAST.append(trail["name"])
    return f"<p>We have your report from {trail['name']}. It is number {LAST.count(trail['name'])}.</p>"

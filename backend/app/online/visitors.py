"""What people without the key may do, and how often. The free services have limits, and this keeps within them.

A visitor is the internet connection that a request comes from. Its address is not kept: only a scrambled form of it, in
memory, which means nothing after the next start."""

from __future__ import annotations

import hashlib
import math
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from ipaddress import ip_address, ip_network

from fastapi import HTTPException, Request

now = time.monotonic
# Cloudflare stands before every service on Render. It writes the real address here, and refuses a request that brings
# this header along. X-Forwarded-For and True-Client-IP are passed on as they come, so anybody can make them up.
REAL_ADDRESS = "cf-connecting-ip"
DAY, MINUTE = 24 * 3600.0, 60.0


class TooMany(Exception):
    """A limit is reached. The text says which one, and when there is room again."""

    def __init__(self, rule: str, wait_s: float):
        super().__init__(f"{rule} The next one is possible in {how_long(wait_s)}.")
        self.wait_s = math.ceil(wait_s)


@dataclass(frozen=True)
class Limit:
    what: str
    each: int  # for one visitor
    everybody: int | None = None  # for all of them together
    within_s: float = DAY

    def rule(self, most: int, whom: str) -> str:
        return f"{most} {self.what} a {'day' if self.within_s == DAY else 'minute'} are the most for {whom}."


class Visitors:
    def __init__(self) -> None:
        self._secret = secrets.token_bytes(16)
        self._seen: dict[str, deque[tuple[float, str]]] = defaultdict(deque)  # when it was, and who

    def who(self, request: Request) -> str:
        """A name for the connection. Without Cloudflare in front, all that come from one place are one visitor."""
        address = request.headers.get(REAL_ADDRESS) or (request.client.host if request.client else "")
        return hashlib.blake2b(_home(address).encode(), key=self._secret, digest_size=8).hexdigest()

    def check(self, limit: Limit, who: str) -> None:
        """Refuses if there is no room. `count` comes later, once the thing has really been done."""
        seen, t = self._seen[limit.what], now()
        while seen and seen[0][0] <= t - limit.within_s:
            seen.popleft()
        mine = [when for when, name in seen if name == who]
        if len(mine) >= limit.each:
            rule = limit.rule(limit.each, "one internet connection")
            raise TooMany(rule, mine[-limit.each] + limit.within_s - t)
        if limit.everybody is not None and len(seen) >= limit.everybody:
            rule = limit.rule(limit.everybody, "everybody together")
            raise TooMany(rule, seen[-limit.everybody][0] + limit.within_s - t)

    def count(self, limit: Limit, who: str) -> None:
        self._seen[limit.what].append((now(), who))


def _home(address: str) -> str:
    """One home gets a whole block of the new, long addresses, and may change within it as often as it likes."""
    try:
        ip = ip_address(address)
    except ValueError:
        return address
    if ip.version == 6 and ip.ipv4_mapped is None:
        return str(ip_network((ip, 64), strict=False))
    return str(getattr(ip, "ipv4_mapped", None) or ip)


def how_long(seconds: float) -> str:
    for size, name in ((3600, "hours"), (60, "minutes")):
        if seconds >= 1.5 * size:
            return f"{math.ceil(seconds / size)} {name}"
    return "a moment" if seconds < 2 else f"{math.ceil(seconds)} seconds"


class SmallRequests:
    """Nobody has a reason to send this server more than a few lines, and it has little memory to keep them in."""

    def __init__(self, app, most: int):
        self.app, self.most = app, most

    async def __call__(self, scope, receive, send) -> None:
        got = 0

        async def counted():
            nonlocal got
            message = await receive()
            got += len(message.get("body", b""))
            if got > self.most:
                raise HTTPException(413, "That is more than this server reads.")
            return message

        await self.app(scope, counted if scope["type"] == "http" else receive, send)

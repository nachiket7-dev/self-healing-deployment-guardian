"""One answer for everybody who watches.

A free server has a tenth of a processor and may send 5 GB a month. So the room is worked out and packed at most once a
second, however many pages are open, and a page that has it already is only told so."""

from __future__ import annotations

import gzip
import hashlib
import json
import time
from collections.abc import Callable
from typing import Any

from fastapi import Request, Response

now = time.monotonic


class Packed:
    def __init__(self, what: Any):
        self.plain = json.dumps(what, ensure_ascii=False, separators=(",", ":")).encode()
        self.small = gzip.compress(self.plain, 6, mtime=0)
        self.tag = f'"{hashlib.blake2b(self.plain, digest_size=9).hexdigest()}"'

    def answer(self, request: Request) -> Response:
        # A browser keeps the answer, but asks each time whether it still holds, and names the tag of what it has.
        # A server on the way may have put W/ in front of that.
        headers = {"ETag": self.tag, "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
        if self.tag in request.headers.get("if-none-match", ""):
            return Response(status_code=304, headers=headers)
        body = self.plain
        if "gzip" in request.headers.get("accept-encoding", ""):
            body, headers["Content-Encoding"] = self.small, "gzip"
        return Response(body, headers=headers, media_type="application/json")


class Shared:
    """Worked out when somebody asks, and then kept for a moment."""

    def __init__(self, work_out: Callable[[], Any], for_s: float):
        self._work_out, self._for_s = work_out, for_s
        self._packed: Packed | None = None
        self._at = 0.0

    def get(self) -> Packed:
        if self._packed is None or now() - self._at >= self._for_s:
            self._packed, self._at = Packed(self._work_out()), now()
        return self._packed

    def forget(self) -> None:
        """Somebody has just changed something, and wants to see it."""
        self._packed = None

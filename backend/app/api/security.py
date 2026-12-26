"""Other websites may not change anything here.

Any page a person visits can make their browser send a request to this API. The CORS setting only stops that
page from reading the answer; the request itself is still carried out. Browsers do say which site is asking,
in the Origin header, so a change asked for by a site that is not ours is refused. Programs such as curl send
no Origin and are not affected."""

from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import HTTPException, Request, status

READ_ONLY = {"GET", "HEAD", "OPTIONS"}
THIS_COMPUTER = {"localhost", "127.0.0.1", "::1"}


def refuse_other_sites(request: Request) -> None:
    origin = request.headers.get("origin")
    if request.method in READ_ONLY or origin is None or origin in request.app.state.settings.cors_origins:
        return
    # On your own computer the pages may be on any port, for example when 5173 is taken. This is about a page
    # and an API that are both here, so a public server, or a website posing as one of these names, fails it.
    if {urlsplit(origin).hostname, request.url.hostname} <= THIS_COMPUTER:
        return
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Requests from other websites cannot change anything.")

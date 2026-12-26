"""The two places on Render that the guardian may deploy to. This is the only file that knows about Render.

It can start a deploy, read how it is going, and cancel it. Only the two services named here can be touched, and only
with images of this repository. The key it uses can do no more than that either."""

from __future__ import annotations

import httpx

SLOTS = {"a": "guardian-slot-a", "b": "guardian-slot-b"}
IMAGE = "ghcr.io/nachiket7-dev/guardian-trial-slot"  # the image both services were made with; Render insists on it
FINISHED = {"live", "deactivated", "build_failed", "update_failed", "canceled", "pre_deploy_failed"}


class HostError(Exception):
    """Render refused or could not do something. The text is safe to show: it never holds the key."""


class Slots:
    def __init__(self, key: str, allowed: dict[str, str], base: str = "https://api.render.com/v1"):
        """`allowed` maps each version that may be deployed to the tag of its image."""
        self._api = httpx.AsyncClient(base_url=base, headers={"Authorization": f"Bearer {key}"}, timeout=20)
        self._allowed = allowed
        self._ids: dict[str, str] = {}
        self.urls: dict[str, str] = {}

    async def _call(self, method: str, path: str, **kw):
        try:
            res = await self._api.request(method, path, **kw)
        except httpx.HTTPError as err:
            raise HostError(f"Render could not be reached ({type(err).__name__}).") from None
        if res.is_error:
            raise HostError(f"Render answered {res.status_code}: {res.text[:200]}")
        return res.json() if res.content else {}

    async def find(self) -> None:
        """Look up the two services once."""
        for slot, name in SLOTS.items():
            if slot in self.urls:
                continue
            found = [s["service"] for s in await self._call("GET", "/services", params={"name": name})]
            match = [s for s in found if s["name"] == name]
            if len(match) != 1:
                raise HostError(f"Expected one Render service called {name}, found {len(match)}.")
            self._ids[slot], self.urls[slot] = match[0]["id"], match[0]["serviceDetails"]["url"]

    async def deploy(self, slot: str, version: str) -> str:
        if slot not in SLOTS or version not in self._allowed:
            raise ValueError(f"This guardian may not deploy {version} to {slot}.")
        body = {"imageUrl": f"{IMAGE}:{self._allowed[version]}"}
        answer = await self._call("POST", f"/services/{self._ids[slot]}/deploys", json=body)
        if "id" not in answer:
            raise HostError("Render is still busy with an earlier deploy. Try again in a few minutes.")
        return answer["id"]

    async def status(self, slot: str, deploy_id: str) -> str:
        return (await self._call("GET", f"/services/{self._ids[slot]}/deploys/{deploy_id}"))["status"]

    async def cancel(self, slot: str, deploy_id: str) -> None:
        await self._call("POST", f"/services/{self._ids[slot]}/deploys/{deploy_id}/cancel")

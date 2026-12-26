"""The two places the guardian may deploy to. This is the only file that knows about Render.

It can start a deploy, read how a deploy is going and cancel it. Only the two services named here can be touched, and
only with the versions listed here."""

from __future__ import annotations

import os

import httpx

SLOTS = {"a": "guardian-slot-a", "b": "guardian-slot-b"}
VERSIONS = ("good-1", "good-2", "broken", "never-starts")
IMAGE = os.getenv("SLOT_IMAGE", "ghcr.io/nachiket7-dev/guardian-trial-slot")
FINISHED = {"live", "deactivated", "build_failed", "update_failed", "canceled", "pre_deploy_failed"}


class Slots:
    def __init__(self, key: str, base: str = "https://api.render.com/v1"):
        self._api = httpx.AsyncClient(base_url=base, headers={"Authorization": f"Bearer {key}"}, timeout=20)
        self._ids: dict[str, str] = {}
        self.urls: dict[str, str] = {}

    async def _call(self, method: str, path: str, **kw):
        res = await self._api.request(method, path, **kw)
        if res.is_error:  # say which call failed, never the headers: they hold the key
            raise RuntimeError(f"Render answered {res.status_code} to {method} {path}: {res.text[:200]}")
        return res.json() if res.content else {}

    async def find(self) -> None:
        for slot, name in SLOTS.items():
            found = [s["service"] for s in await self._call("GET", "/services", params={"name": name})]
            match = [s for s in found if s["name"] == name]
            if len(match) != 1:
                raise RuntimeError(f"Expected one Render service called {name}, found {len(match)}.")
            self._ids[slot], self.urls[slot] = match[0]["id"], match[0]["serviceDetails"]["url"]

    async def deploy(self, slot: str, version: str) -> str:
        if version not in VERSIONS:
            raise ValueError(f"{version} is not a version this guardian may deploy.")
        body = {"imageUrl": f"{IMAGE}:{version}"}
        answer = await self._call("POST", f"/services/{self._ids[slot]}/deploys", json=body)
        if "id" not in answer:
            raise RuntimeError(
                f"Render queued the deploy to slot {slot} behind another one and gave it no number."
            )
        return answer["id"]

    async def status(self, slot: str, deploy_id: str) -> str:
        return (await self._call("GET", f"/services/{self._ids[slot]}/deploys/{deploy_id}"))["status"]

    async def cancel(self, slot: str, deploy_id: str) -> None:
        await self._call("POST", f"/services/{self._ids[slot]}/deploys/{deploy_id}/cancel")

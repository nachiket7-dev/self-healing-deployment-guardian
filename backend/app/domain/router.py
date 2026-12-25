"""The traffic switch, and the rule that it may only ever point at the sandbox."""

from __future__ import annotations

SANDBOX_TARGETS: tuple[str, ...] = ("v1", "v2")
STABLE_VERSION = "v1"  # the last good version: what a rollback goes back to
RELEASE_VERSION = "v2"  # the new version the guardian watches


class SafetyViolation(Exception):
    """Raised when something tries to route traffic outside the sandbox demo service."""


class Router:
    """Holds which version is active. The only code allowed to change it is `switch`."""

    def __init__(self, active: str = "v1", targets: tuple[str, ...] = SANDBOX_TARGETS):
        self._targets = targets
        self.history: list[str] = []
        self.active = active
        self.history = [active]

    def switch(self, target: str) -> None:
        if target not in self._targets or target not in SANDBOX_TARGETS:
            raise SafetyViolation(
                f"Refusing to route to '{target}'. Only the sandbox demo versions "
                f"({', '.join(SANDBOX_TARGETS)}) can be switched."
            )
        self.active = target
        self.history.append(target)

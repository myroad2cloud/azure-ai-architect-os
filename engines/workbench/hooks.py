"""Lifecycle hooks for the workbench.

A hook is an ordinary function called by the service at a real workflow boundary, so the CLI, the web UI and the tests
all pass through it. A "before" hook may raise HookBlocked to stop the step; an "after" hook records a finding or
raises HookBlocked to mark the result invalid. Hooks never read or write document contents into the log.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass


class HookBlocked(Exception):
    """A hook refused the step. The message is safe to show to the user."""


Hook = Callable[[dict], None]

# Event, trigger, and where it is built. Every event in the release 0.3 inventory is now wired.
INVENTORY: dict[str, tuple[str, str]] = {
    "before_upload": ("file accepted for intake", "built (slice 1)"),
    "after_extraction": ("parser or rules finished", "built (slice 1)"),
    "before_mcp_call": ("research request created", "built (slice 3)"),
    "after_mcp_response": ("search or fetch returned", "built (slice 3)"),
    "before_estimate": ("user starts an estimate run", "built (slice 2)"),
    "after_estimate": ("engine returned", "built (slice 2)"),
    "on_material_edit": ("scope, rate, deadline or quantity changed", "built (slice 2)"),
    "before_export": ("user selects snapshot and audience", "built (slice 4)"),
    "after_export": ("artifact written", "built (slice 4)"),
}


@dataclass
class Hooks:
    def __post_init__(self) -> None:
        self._handlers: dict[str, list[tuple[str, Hook]]] = defaultdict(list)

    def on(self, event: str, name: str, handler: Hook) -> None:
        if event not in INVENTORY:
            raise ValueError(f"unknown hook event {event!r}")
        self._handlers[event].append((name, handler))

    def fire(self, event: str, context: dict) -> list[str]:
        """Run every handler for the event. Returns the names that ran; a HookBlocked propagates."""
        ran = []
        for name, handler in self._handlers[event]:
            handler(context)
            ran.append(name)
        return ran

    def registered(self) -> dict[str, list[str]]:
        return {event: [name for name, _ in handlers] for event, handlers in self._handlers.items()}

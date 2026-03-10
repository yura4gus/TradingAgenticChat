"""Action registry — direct handler dispatch without Chainlit decorators.

Phase 4: ``DirectActionRegistry`` stores handlers in a plain dict
and dispatches them when the server receives an action event.

Usage::

    from chat.action_registry import registry

    @registry.register("confirm_execute")
    async def on_confirm(action):
        ...

    # Or register imperatively
    registry.register("cancel_setup")(on_cancel)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from types import SimpleNamespace
from typing import Any, Awaitable, Callable

ActionHandler = Callable[..., Awaitable[None]]


class ActionRegistry(ABC):
    """Abstract action dispatch interface."""

    @abstractmethod
    def register(self, name: str) -> Callable[[ActionHandler], ActionHandler]:
        """Decorator to register an action handler by name."""

    @abstractmethod
    async def dispatch(self, name: str, payload: dict[str, Any]) -> None:
        """Dispatch an action by name."""

    @abstractmethod
    def get_handler(self, name: str) -> ActionHandler | None:
        """Return the registered handler for a given action name."""


class DirectActionRegistry(ActionRegistry):
    """Direct handler dispatch — no Chainlit dependency."""

    def __init__(self) -> None:
        self._handlers: dict[str, ActionHandler] = {}

    def register(self, name: str) -> Callable[[ActionHandler], ActionHandler]:
        """Register an action handler by name."""

        def decorator(fn: ActionHandler) -> ActionHandler:
            self._handlers[name] = fn
            return fn

        return decorator

    async def dispatch(self, name: str, payload: dict[str, Any]) -> None:
        handler = self._handlers.get(name)
        if handler is None:
            raise KeyError(f"No action handler registered for '{name}'")
        action = SimpleNamespace(name=name, payload=payload)
        await handler(action)

    def get_handler(self, name: str) -> ActionHandler | None:
        return self._handlers.get(name)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

registry: ActionRegistry = DirectActionRegistry()

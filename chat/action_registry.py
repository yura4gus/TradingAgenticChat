"""Action registry — decouples action handler registration from Chainlit decorators.

Phase 0: ``ChainlitActionRegistry`` wraps ``@cl.action_callback(name)`` so that
existing Chainlit transport continues to work.

Phase 1+: ``RestActionRegistry`` dispatches actions from REST/WS commands
without Chainlit.

Usage::

    from chat.action_registry import registry

    # Register a handler
    @registry.register("confirm_execute")
    async def on_confirm(action):
        ...

    # Or register imperatively
    registry.register("cancel_setup")(on_cancel)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable, Awaitable


ActionHandler = Callable[..., Awaitable[None]]


class ActionRegistry(ABC):
    """Abstract action dispatch interface."""

    @abstractmethod
    def register(self, name: str) -> Callable[[ActionHandler], ActionHandler]:
        """Decorator to register an action handler by name."""

    @abstractmethod
    async def dispatch(self, name: str, payload: dict[str, Any]) -> None:
        """Dispatch an action by name (for non-Chainlit transports)."""

    @abstractmethod
    def get_handler(self, name: str) -> ActionHandler | None:
        """Return the registered handler for a given action name."""


class ChainlitActionRegistry(ActionRegistry):
    """Default implementation — wraps @cl.action_callback."""

    def __init__(self) -> None:
        self._handlers: dict[str, ActionHandler] = {}

    def register(self, name: str) -> Callable[[ActionHandler], ActionHandler]:
        """Register via @cl.action_callback AND store in local registry."""
        import chainlit as cl

        def decorator(fn: ActionHandler) -> ActionHandler:
            self._handlers[name] = fn
            # Also register with Chainlit so the WS transport works
            return cl.action_callback(name)(fn)

        return decorator

    async def dispatch(self, name: str, payload: dict[str, Any]) -> None:
        handler = self._handlers.get(name)
        if handler is None:
            raise KeyError(f"No action handler registered for '{name}'")
        # Create a minimal action-like object for the handler
        from types import SimpleNamespace

        action = SimpleNamespace(name=name, payload=payload)
        await handler(action)

    def get_handler(self, name: str) -> ActionHandler | None:
        return self._handlers.get(name)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

registry: ActionRegistry = ChainlitActionRegistry()

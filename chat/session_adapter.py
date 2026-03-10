"""Session storage adapter — single point of coupling to Chainlit's user_session.

Phase 0: ``ChainlitSessionAdapter`` delegates every call to ``cl.user_session``.
Phase 1+: Swap the implementation to ``EventStoreAdapter`` without touching callers.

Usage::

    from chat.session_adapter import session
    value = session.get("key")
    session.set("key", value)

The module-level ``session`` singleton is the only object other modules should use.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class SessionAdapter(ABC):
    """Abstract session storage interface.

    Every call that currently goes to ``cl.user_session.get/set`` should
    go through this interface instead.
    """

    @abstractmethod
    def get(self, key: str, default: Any = None) -> Any:
        """Read a value from the session store."""

    @abstractmethod
    def set(self, key: str, value: Any) -> None:
        """Write a value to the session store."""


class ChainlitSessionAdapter(SessionAdapter):
    """Default implementation — delegates to ``cl.user_session``."""

    def get(self, key: str, default: Any = None) -> Any:
        import chainlit as cl

        return cl.user_session.get(key, default)

    def set(self, key: str, value: Any) -> None:
        import chainlit as cl

        cl.user_session.set(key, value)


# ---------------------------------------------------------------------------
# Module-level singleton — import this, not the class
# ---------------------------------------------------------------------------

session: SessionAdapter = ChainlitSessionAdapter()

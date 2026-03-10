"""Session storage adapter — per-connection in-memory store.

Phase 4: ``InMemorySessionAdapter`` uses a thread-local-like SID binding
to route ``get()``/``set()`` calls to the correct per-connection dict.

Canonical location: ``runtime.session.adapter``
Backward-compatible import: ``chat.session_adapter``

Usage::

    from runtime.session.adapter import session, bind_sid, unbind_sid
    bind_sid("abc123")
    value = session.get("key")
    session.set("key", value)
"""

from __future__ import annotations

import contextvars
import threading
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


# Context variable holding the current Socket.IO session ID
_current_sid: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "_current_sid",
    default=None,
)


class InMemorySessionAdapter(SessionAdapter):
    """In-memory session store keyed by Socket.IO sid.

    Each connected client gets an isolated dict.  ``bind_sid(sid)``
    must be called before any ``get()``/``set()`` on the current task.
    """

    def __init__(self) -> None:
        self._stores: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def _get_store(self) -> dict[str, Any]:
        sid = _current_sid.get()
        if sid is None:
            raise RuntimeError("No session bound — call bind_sid() first")
        with self._lock:
            if sid not in self._stores:
                self._stores[sid] = {}
            return self._stores[sid]

    def get(self, key: str, default: Any = None) -> Any:
        return self._get_store().get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._get_store()[key] = value

    # -- lifecycle helpers --

    def create(self, sid: str) -> None:
        """Create a fresh store for a new connection."""
        with self._lock:
            self._stores[sid] = {}

    def destroy(self, sid: str) -> None:
        """Remove store when client disconnects."""
        with self._lock:
            self._stores.pop(sid, None)

    def get_store(self, sid: str) -> dict[str, Any]:
        """Direct access by sid (for server-side use outside of request context)."""
        with self._lock:
            return self._stores.get(sid, {})


def bind_sid(sid: str) -> None:
    """Bind the current async context to a Socket.IO session."""
    _current_sid.set(sid)


def unbind_sid() -> None:
    """Clear the session binding."""
    _current_sid.set(None)


def get_current_sid() -> str | None:
    """Return the currently bound sid, or None."""
    return _current_sid.get()


# ---------------------------------------------------------------------------
# Module-level singleton — import this, not the class
# ---------------------------------------------------------------------------

session: SessionAdapter = InMemorySessionAdapter()

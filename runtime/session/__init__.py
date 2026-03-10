"""Runtime session management — adapter, state, models, and typed bindings.

Canonical location for all session/state concerns.
"""

from runtime.session.adapter import (
    SessionAdapter,
    InMemorySessionAdapter,
    bind_sid,
    unbind_sid,
    get_current_sid,
    session,
)
from runtime.session.models import CoinSession, ContextSession

__all__ = [
    "SessionAdapter",
    "InMemorySessionAdapter",
    "bind_sid",
    "unbind_sid",
    "get_current_sid",
    "session",
    "CoinSession",
    "ContextSession",
]

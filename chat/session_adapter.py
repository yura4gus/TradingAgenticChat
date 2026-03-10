"""Backward-compatible re-exports — canonical location is ``runtime.session.adapter``.

All new code should import from ``runtime.session.adapter`` directly.
"""

from runtime.session.adapter import (  # noqa: F401
    InMemorySessionAdapter,
    SessionAdapter,
    bind_sid,
    get_current_sid,
    session,
    unbind_sid,
)

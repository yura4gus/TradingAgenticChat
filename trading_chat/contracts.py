"""Backward-compatible re-exports — canonical location is ``runtime.contracts``.

All new code should import from ``runtime.contracts`` directly.
"""

from runtime.contracts import (  # noqa: F401
    CommandEnvelope,
    CommandType,
    EventEnvelope,
    EventType,
    TerminalStatus,
    _new_id,
    _utcnow,
)

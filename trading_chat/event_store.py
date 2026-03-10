"""Backward-compatible re-exports — canonical location is ``runtime.events.event_store``.

All new code should import from ``runtime.events.event_store`` directly.
"""

from runtime.events.event_store import (  # noqa: F401
    EventStore,
    MemoryEventStore,
    _MAX_EVENTS_PER_CONTEXT,
    get_event_store,
    reset_event_store,
)

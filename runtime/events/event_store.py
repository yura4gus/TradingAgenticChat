"""Append-only event store.

The event store is the system of record for all state changes. Every
``EventEnvelope`` is appended here before being delivered to the frontend.

Backends:
  - ``MemoryEventStore`` — in-process list (default, dev/test)
  - Future: ``RedisEventStore``, ``PostgresEventStore``

Canonical location: ``runtime.events.event_store``
Backward-compatible import: ``trading_chat.event_store``

Usage::

    from runtime.events.event_store import get_event_store
    store = get_event_store()
    await store.append(event)
    events = await store.get_events("coin:ETH")
"""

from __future__ import annotations

import asyncio
import os
from abc import ABC, abstractmethod
from collections import defaultdict

from logging_config import get_logger
from runtime.contracts import EventEnvelope, EventType

logger = get_logger(__name__)

# Max events per context before oldest are trimmed (memory backend only)
_MAX_EVENTS_PER_CONTEXT = int(os.environ.get("EVENT_STORE_MAX_PER_CONTEXT", "2000"))


class EventStore(ABC):
    """Abstract append-only event store."""

    @abstractmethod
    async def append(self, event: EventEnvelope) -> None:
        """Append a single event. Must be idempotent on event_id."""

    @abstractmethod
    async def get_events(
        self,
        context_id: str,
        *,
        event_type: EventType | None = None,
        after_event_id: str | None = None,
        limit: int = 500,
    ) -> list[EventEnvelope]:
        """Return events for a context, optionally filtered."""

    @abstractmethod
    async def get_latest(
        self,
        context_id: str,
        event_type: EventType,
    ) -> EventEnvelope | None:
        """Return the most recent event of a given type for a context."""

    @abstractmethod
    async def get_all_context_ids(self) -> list[str]:
        """Return all context IDs that have at least one event."""

    @abstractmethod
    async def clear_context(self, context_id: str) -> int:
        """Remove all events for a context. Returns count removed."""


class MemoryEventStore(EventStore):
    """In-process append-only event store backed by lists.

    Thread-safe via asyncio.Lock (single event loop assumed).
    Events are trimmed per context when they exceed ``_MAX_EVENTS_PER_CONTEXT``.
    """

    def __init__(self) -> None:
        self._events: dict[str, list[EventEnvelope]] = defaultdict(list)
        self._seen_ids: set[str] = set()
        self._lock = asyncio.Lock()

    async def append(self, event: EventEnvelope) -> None:
        async with self._lock:
            if event.event_id in self._seen_ids:
                return  # idempotent
            self._seen_ids.add(event.event_id)
            ctx_events = self._events[event.context_id]
            ctx_events.append(event)
            if len(ctx_events) > _MAX_EVENTS_PER_CONTEXT:
                # Trim oldest, keep last _MAX_EVENTS_PER_CONTEXT
                trimmed = ctx_events[-_MAX_EVENTS_PER_CONTEXT:]
                self._events[event.context_id] = trimmed

    async def get_events(
        self,
        context_id: str,
        *,
        event_type: EventType | None = None,
        after_event_id: str | None = None,
        limit: int = 500,
    ) -> list[EventEnvelope]:
        async with self._lock:
            events = list(self._events.get(context_id, []))

        # Filter by type
        if event_type is not None:
            events = [e for e in events if e.event_type == event_type]

        # Skip past after_event_id
        if after_event_id is not None:
            idx = next(
                (i for i, e in enumerate(events) if e.event_id == after_event_id),
                None,
            )
            if idx is not None:
                events = events[idx + 1 :]
            else:
                events = []

        return events[:limit]

    async def get_latest(
        self,
        context_id: str,
        event_type: EventType,
    ) -> EventEnvelope | None:
        async with self._lock:
            events = self._events.get(context_id, [])
            for event in reversed(events):
                if event.event_type == event_type:
                    return event
        return None

    async def get_all_context_ids(self) -> list[str]:
        async with self._lock:
            return [k for k, v in self._events.items() if v]

    async def clear_context(self, context_id: str) -> int:
        async with self._lock:
            events = self._events.pop(context_id, [])
            for e in events:
                self._seen_ids.discard(e.event_id)
            return len(events)

    @property
    def event_count(self) -> int:
        """Total events across all contexts (for monitoring)."""
        return sum(len(v) for v in self._events.values())


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_store: EventStore | None = None


def get_event_store() -> EventStore:
    """Return the global EventStore singleton (lazy init)."""
    global _store
    if _store is None:
        _store = MemoryEventStore()
        logger.info("EventStore initialized (memory backend)")
    return _store


def reset_event_store() -> None:
    """Reset the global singleton (for testing)."""
    global _store
    _store = None

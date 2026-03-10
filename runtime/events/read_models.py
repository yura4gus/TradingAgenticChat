"""Materialized read models — derived views of the event log per context.

Read models provide fast point-in-time snapshots of context state by
replaying events from the ``EventStore``. They are rebuilt on demand
(or incrementally as events arrive via ``apply_event``).

Canonical location: ``runtime.events.read_models``
Backward-compatible import: ``trading_chat.read_models``

Usage::

    from runtime.events.read_models import ReadModelStore
    rm = ReadModelStore(event_store)
    await rm.rebuild("coin:ETH")
    snapshot = rm.get_snapshot("coin:ETH")
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from runtime.contracts import EventEnvelope, EventType
from runtime.events.event_store import EventStore


@dataclass
class ContextReadModel:
    """Materialized snapshot of a single context's current state.

    Built by replaying events — each event type handler updates
    the relevant field.
    """

    context_id: str

    # Latest domain states (last-writer-wins per event type)
    request_state: dict[str, Any] | None = None
    process_state: dict[str, Any] | None = None
    flow_state: dict[str, Any] | None = None
    setup_state: dict[str, Any] | None = None
    pipeline_summary: dict[str, Any] | None = None
    credits_state: dict[str, Any] | None = None
    asset_state: dict[str, Any] | None = None
    profile_state: dict[str, Any] | None = None
    llm_state: dict[str, Any] | None = None

    # Ordered lists
    messages: list[dict[str, Any]] = field(default_factory=list)
    widgets: list[dict[str, Any]] = field(default_factory=list)
    step_outputs: list[dict[str, Any]] = field(default_factory=list)

    # Event tracking
    last_event_id: str | None = None
    event_count: int = 0

    def apply_event(self, event: EventEnvelope) -> None:
        """Apply a single event to update the read model."""
        self.last_event_id = event.event_id
        self.event_count += 1

        t = event.event_type
        p = event.payload

        if t == EventType.REQUEST_STATE:
            self.request_state = p
        elif t == EventType.PROCESS_STATE:
            self.process_state = p
        elif t == EventType.FLOW_STATE:
            self.flow_state = p
        elif t == EventType.SETUP_STATE:
            self.setup_state = p
        elif t == EventType.PIPELINE_SUMMARY:
            self.pipeline_summary = p
        elif t == EventType.CREDITS_STATE:
            self.credits_state = p
        elif t == EventType.ASSET_STATE:
            self.asset_state = p
        elif t == EventType.PROFILE_STATE:
            self.profile_state = p
        elif t == EventType.LLM_STATE:
            self.llm_state = p
        elif t == EventType.MESSAGE:
            self.messages.append(p)
        elif t == EventType.WIDGET:
            self.widgets.append(p)
        elif t == EventType.STEP_OUTPUT:
            self.step_outputs.append(p)

    def to_dict(self) -> dict[str, Any]:
        """Serialize for API responses."""
        return {
            "context_id": self.context_id,
            "request_state": self.request_state,
            "process_state": self.process_state,
            "flow_state": self.flow_state,
            "setup_state": self.setup_state,
            "pipeline_summary": self.pipeline_summary,
            "credits_state": self.credits_state,
            "asset_state": self.asset_state,
            "profile_state": self.profile_state,
            "llm_state": self.llm_state,
            "message_count": len(self.messages),
            "widget_count": len(self.widgets),
            "last_event_id": self.last_event_id,
            "event_count": self.event_count,
        }


class ReadModelStore:
    """Manages read models for all contexts.

    Provides both incremental updates (``apply_event``) and
    full rebuilds from the event store.
    """

    def __init__(self, event_store: EventStore) -> None:
        self._event_store = event_store
        self._models: dict[str, ContextReadModel] = {}

    def apply_event(self, event: EventEnvelope) -> None:
        """Incrementally apply a single event to the read model."""
        model = self._models.get(event.context_id)
        if model is None:
            model = ContextReadModel(context_id=event.context_id)
            self._models[event.context_id] = model
        model.apply_event(event)

    async def rebuild(self, context_id: str) -> ContextReadModel:
        """Rebuild a read model from scratch by replaying all events."""
        events = await self._event_store.get_events(context_id, limit=10000)
        model = ContextReadModel(context_id=context_id)
        for event in events:
            model.apply_event(event)
        self._models[context_id] = model
        return model

    def get_snapshot(self, context_id: str) -> ContextReadModel | None:
        """Return the current read model snapshot, or None if not built."""
        return self._models.get(context_id)

    def get_or_create(self, context_id: str) -> ContextReadModel:
        """Return existing read model or create an empty one."""
        if context_id not in self._models:
            self._models[context_id] = ContextReadModel(context_id=context_id)
        return self._models[context_id]

    async def rebuild_all(self) -> int:
        """Rebuild read models for all contexts in the event store."""
        context_ids = await self._event_store.get_all_context_ids()
        for ctx_id in context_ids:
            await self.rebuild(ctx_id)
        return len(context_ids)

    def clear(self, context_id: str) -> None:
        """Remove a read model."""
        self._models.pop(context_id, None)

    def clear_all(self) -> None:
        """Remove all read models (for testing)."""
        self._models.clear()

    @property
    def context_count(self) -> int:
        return len(self._models)

"""Per-context session state containers.

Contains both ``CoinSession`` (backward-compatible, symbol-based) and
``ContextSession`` (generalized, ContextId-based).

Canonical location: ``runtime.session.models``
Backward-compatible imports:
  - ``chat.coin_session.CoinSession``
  - ``chat.context_session.ContextSession``
"""

from __future__ import annotations

import uuid as _uuid
from dataclasses import dataclass, field
from typing import Any

from models.context import ContextId


def generate_chat_id() -> str:
    """Generate a short, URL-friendly chat ID (12 hex chars)."""
    return _uuid.uuid4().hex[:12]


# ---------------------------------------------------------------------------
# CoinSession (backward-compatible)
# ---------------------------------------------------------------------------


@dataclass
class CoinSession:
    """Per-coin session state container (backward-compatible wrapper).

    Delegates to ``ContextSession`` internally but preserves the
    ``symbol``-based constructor that existing code expects.
    """

    symbol: str

    # --- Chat identity (unique per coin-session, survives save/restore) ---
    chat_id: str = field(default_factory=generate_chat_id)

    # --- Per-coin state (formerly flat cl.user_session keys) ---
    positions: dict[str, Any] = field(default_factory=dict)
    last_snapshot: Any = None
    pending_plan: Any = None
    trade_setups: dict[str, Any] = field(default_factory=dict)

    # --- Per-coin state (formerly in *_by_coin dicts) ---
    request_state: dict[str, Any] | None = None
    flow_state: dict[str, Any] | None = None
    setup_state: dict[str, Any] | None = None
    pipeline_summaries: list[dict[str, Any]] = field(default_factory=list)
    state_events: list[dict[str, Any]] = field(default_factory=list)

    # --- Widget stack for hydration ---
    widget_stack: list[dict[str, Any]] = field(default_factory=list)

    # --- Lifecycle ---
    active_request_id: str | None = None
    completion_state: str = "idle"
    hydration_state: str = "empty"

    # --- Per-coin process traces (Phase 2: replaces session-global process_trace_map) ---
    process_traces: dict[str, dict[str, Any]] = field(default_factory=dict)

    # --- Request records (Process UX V2: unified per-request records) ---
    request_records: list[dict[str, Any]] = field(default_factory=list)

    # --- Message stack for cross-coin text messages queued during mismatch ---
    message_stack: list[dict[str, Any]] = field(default_factory=list)

    # --- Limits ---
    MAX_STATE_EVENTS: int = field(default=160, repr=False)
    MAX_PIPELINE_SUMMARIES: int = field(default=20, repr=False)
    MAX_WIDGET_STACK: int = field(default=50, repr=False)
    MAX_REQUEST_RECORDS: int = field(default=50, repr=False)
    MAX_MESSAGE_STACK: int = field(default=50, repr=False)

    @property
    def context_id(self) -> ContextId:
        """Return a ContextId for this coin session."""
        return ContextId.coin(self.symbol)

    # --- Request lifecycle (Phase 1: Completion Gate) ---

    def start_request(self, request_id: str) -> None:
        """Mark a new request as active for this coin."""
        self.active_request_id = request_id
        self.completion_state = "in_progress"

    def is_request_active(self, request_id: str) -> bool:
        """Check if the given request_id is the currently active one."""
        if not request_id:
            return True  # allow events without request_id (legacy compat)
        return self.active_request_id == request_id

    def complete_request(self, request_id: str) -> None:
        """Mark request as done and compact state_events."""
        if self.active_request_id == request_id:
            self.active_request_id = None
            self.completion_state = "done"
        self.compact_state_events(request_id)

    def compact_state_events(self, request_id: str) -> None:
        """Remove intermediate state_events for a completed request.

        Keep only the final snapshot (status=done) per request_id and all
        events that belong to other requests or have no requestId.
        """
        if not request_id:
            return
        final_event: dict[str, Any] | None = None
        kept: list[dict[str, Any]] = []
        for ev in self.state_events:
            ev_rid = ev.get("requestId", "")
            if ev_rid != request_id:
                kept.append(ev)
                continue
            # For matching request_id, keep only the last done event
            if ev.get("status") == "done":
                final_event = ev
            # Drop all intermediate events for this request_id
        if final_event is not None:
            kept.append(final_event)
        self.state_events = kept

    def buffer_state_event(self, payload: dict[str, Any]) -> None:
        self.state_events.append(payload)
        if len(self.state_events) > self.MAX_STATE_EVENTS:
            self.state_events = self.state_events[-self.MAX_STATE_EVENTS :]

    def append_pipeline_summary(self, payload: dict[str, Any]) -> None:
        self.pipeline_summaries.append(payload)
        if len(self.pipeline_summaries) > self.MAX_PIPELINE_SUMMARIES:
            self.pipeline_summaries = self.pipeline_summaries[-self.MAX_PIPELINE_SUMMARIES :]

    def append_widget(self, widget: dict[str, Any]) -> None:
        self.widget_stack.append(widget)
        if len(self.widget_stack) > self.MAX_WIDGET_STACK:
            self.widget_stack = self.widget_stack[-self.MAX_WIDGET_STACK :]

    def append_request_record(self, record: dict[str, Any]) -> None:
        self.request_records.append(record)
        if len(self.request_records) > self.MAX_REQUEST_RECORDS:
            self.request_records = self.request_records[-self.MAX_REQUEST_RECORDS:]

    def append_message(self, message: dict[str, Any]) -> None:
        """Queue a text message for later hydration replay (cross-coin mismatch)."""
        self.message_stack.append(message)
        if len(self.message_stack) > self.MAX_MESSAGE_STACK:
            self.message_stack = self.message_stack[-self.MAX_MESSAGE_STACK:]

    @property
    def pipeline_summary(self) -> dict[str, Any] | None:
        return self.pipeline_summaries[-1] if self.pipeline_summaries else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "chat_id": self.chat_id,
            "positions": self.positions,
            "last_snapshot": self.last_snapshot,
            "pending_plan": self.pending_plan,
            "trade_setups": self.trade_setups,
            "request_state": self.request_state,
            "flow_state": self.flow_state,
            "setup_state": self.setup_state,
            "pipeline_summaries": self.pipeline_summaries,
            "pipeline_summary": self.pipeline_summary,
            "state_events": self.state_events,
            "widget_stack": self.widget_stack,
            "message_stack": self.message_stack,
            "active_request_id": self.active_request_id,
            "completion_state": self.completion_state,
            "hydration_state": self.hydration_state,
            "process_traces": self.process_traces,
            "request_records": self.request_records,
        }

    @classmethod
    def from_dict(cls, symbol: str, data: dict[str, Any]) -> CoinSession:
        return cls(
            symbol=symbol,
            chat_id=data.get("chat_id") or generate_chat_id(),
            positions=data.get("positions", {}),
            last_snapshot=data.get("last_snapshot"),
            pending_plan=data.get("pending_plan"),
            trade_setups=data.get("trade_setups", {}),
            request_state=data.get("request_state"),
            flow_state=data.get("flow_state"),
            setup_state=data.get("setup_state"),
            pipeline_summaries=data.get("pipeline_summaries", []) or [],
            state_events=data.get("state_events", []) or [],
            widget_stack=data.get("widget_stack", []) or [],
            message_stack=data.get("message_stack", []) or [],
            active_request_id=data.get("active_request_id"),
            completion_state=data.get("completion_state", "idle"),
            hydration_state=data.get("hydration_state", "empty"),
            process_traces=data.get("process_traces", {}) or {},
            request_records=data.get("request_records", []) or [],
        )


# ---------------------------------------------------------------------------
# ContextSession (generalized)
# ---------------------------------------------------------------------------


@dataclass
class ContextSession:
    """Isolated state container for a single context.

    Every field that previously lived as a flat ``cl.user_session`` key
    or inside a ``*_by_coin`` dict is now namespaced here.
    """

    context_id: ContextId

    # --- Per-context state (formerly flat cl.user_session keys) ---
    positions: dict[str, Any] = field(default_factory=dict)
    last_snapshot: Any = None
    pending_plan: Any = None
    trade_setups: dict[str, Any] = field(default_factory=dict)

    # --- Per-context state (formerly in *_by_coin dicts) ---
    request_state: dict[str, Any] | None = None
    flow_state: dict[str, Any] | None = None
    setup_state: dict[str, Any] | None = None
    pipeline_summaries: list[dict[str, Any]] = field(default_factory=list)
    state_events: list[dict[str, Any]] = field(default_factory=list)

    # --- Widget stack for hydration ---
    widget_stack: list[dict[str, Any]] = field(default_factory=list)

    # --- Lifecycle ---
    completion_state: str = "idle"  # idle | in_progress | completed
    hydration_state: str = "empty"  # empty | partial | full

    # --- Limits ---
    MAX_STATE_EVENTS: int = field(default=160, repr=False)
    MAX_PIPELINE_SUMMARIES: int = field(default=20, repr=False)
    MAX_WIDGET_STACK: int = field(default=50, repr=False)

    # --- Backward compatibility: symbol property ---
    @property
    def symbol(self) -> str:
        """Return the coin symbol for coin contexts (backward compat)."""
        if self.context_id.is_coin:
            return self.context_id.key
        return str(self.context_id)

    def buffer_state_event(self, payload: dict[str, Any]) -> None:
        """Append a state event, trimming to cap if needed."""
        self.state_events.append(payload)
        if len(self.state_events) > self.MAX_STATE_EVENTS:
            self.state_events = self.state_events[-self.MAX_STATE_EVENTS :]

    def append_pipeline_summary(self, payload: dict[str, Any]) -> None:
        """Append a pipeline summary, trimming to cap if needed."""
        self.pipeline_summaries.append(payload)
        if len(self.pipeline_summaries) > self.MAX_PIPELINE_SUMMARIES:
            self.pipeline_summaries = self.pipeline_summaries[-self.MAX_PIPELINE_SUMMARIES :]

    def append_widget(self, widget: dict[str, Any]) -> None:
        """Append a widget to the hydration stack, trimming to cap."""
        self.widget_stack.append(widget)
        if len(self.widget_stack) > self.MAX_WIDGET_STACK:
            self.widget_stack = self.widget_stack[-self.MAX_WIDGET_STACK :]

    @property
    def pipeline_summary(self) -> dict[str, Any] | None:
        """Return the latest pipeline summary (or None)."""
        return self.pipeline_summaries[-1] if self.pipeline_summaries else None

    # --- Serialization (for storage backend) ---

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dict for storage."""
        return {
            "context_id": str(self.context_id),
            "positions": self.positions,
            "last_snapshot": self.last_snapshot,
            "pending_plan": self.pending_plan,
            "trade_setups": self.trade_setups,
            "request_state": self.request_state,
            "flow_state": self.flow_state,
            "setup_state": self.setup_state,
            "pipeline_summaries": self.pipeline_summaries,
            "pipeline_summary": self.pipeline_summary,
            "state_events": self.state_events,
            "widget_stack": self.widget_stack,
            "completion_state": self.completion_state,
            "hydration_state": self.hydration_state,
        }

    @classmethod
    def from_dict(cls, context_id: ContextId, data: dict[str, Any]) -> ContextSession:
        """Deserialize from a plain dict (e.g. from storage backend)."""
        return cls(
            context_id=context_id,
            positions=data.get("positions", {}),
            last_snapshot=data.get("last_snapshot"),
            pending_plan=data.get("pending_plan"),
            trade_setups=data.get("trade_setups", {}),
            request_state=data.get("request_state"),
            flow_state=data.get("flow_state"),
            setup_state=data.get("setup_state"),
            pipeline_summaries=data.get("pipeline_summaries", []) or [],
            state_events=data.get("state_events", []) or [],
            widget_stack=data.get("widget_stack", []) or [],
            completion_state=data.get("completion_state", "idle"),
            hydration_state=data.get("hydration_state", "empty"),
        )

    @classmethod
    def from_symbol(cls, symbol: str, data: dict[str, Any] | None = None) -> ContextSession:
        """Backward-compatible factory: create from a coin symbol string."""
        ctx = ContextId.coin(symbol)
        if data:
            return cls.from_dict(ctx, data)
        return cls(context_id=ctx)

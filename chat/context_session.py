"""Per-context session state container.

``ContextSession`` encapsulates all mutable state that belongs to a single
context (coin, portfolio, research, execution). It generalizes the former
``CoinSession`` to support any ``ContextId``.

For backward compatibility, ``CoinSession`` is re-exported as an alias.

Usage::

    from chat.context_session import ContextSession
    from models.context import ContextId

    session = ContextSession(context_id=ContextId.coin("BTC"))
    session.positions["pos-1"] = {...}
    session.state_events.append(event)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from models.context import ContextId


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

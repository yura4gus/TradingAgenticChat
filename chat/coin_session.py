"""Backward-compatible alias — CoinSession is now ContextSession.

All new code should import from ``chat.context_session`` directly.
This module exists only so existing imports keep working during migration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from models.context import ContextId


@dataclass
class CoinSession:
    """Per-coin session state container (backward-compatible wrapper).

    Delegates to ``ContextSession`` internally but preserves the
    ``symbol``-based constructor that existing code expects.
    """

    symbol: str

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
    completion_state: str = "idle"
    hydration_state: str = "empty"

    # --- Limits ---
    MAX_STATE_EVENTS: int = field(default=160, repr=False)
    MAX_PIPELINE_SUMMARIES: int = field(default=20, repr=False)
    MAX_WIDGET_STACK: int = field(default=50, repr=False)

    @property
    def context_id(self) -> ContextId:
        """Return a ContextId for this coin session."""
        return ContextId.coin(self.symbol)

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

    @property
    def pipeline_summary(self) -> dict[str, Any] | None:
        return self.pipeline_summaries[-1] if self.pipeline_summaries else None

    def to_dict(self) -> dict[str, Any]:
        return {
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
    def from_dict(cls, symbol: str, data: dict[str, Any]) -> CoinSession:
        return cls(
            symbol=symbol,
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

"""Typed session state wrapper — property accessors over the raw dict.

Provides IDE-discoverable, type-annotated access to session keys.
Backed by the same ``InMemorySessionAdapter`` — no migration required,
just import ``typed_session`` (alias ``ts``) and use properties instead of
raw ``session.get("key")``.

Canonical location: ``runtime.session.bindings``
Backward-compatible import: ``chat.typed_session``

Usage::

    from runtime.session.bindings import typed_session as ts

    profile = ts.profile          # UserProfile | None
    ts.profile = new_profile      # type-checked by IDE
    asset = ts.asset              # Asset | None
    setups = ts.trade_setups      # dict[str, Any]  (never None)
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from runtime.session.adapter import session

if TYPE_CHECKING:
    from agents.base_agent import BaseAgent
    from agents.position_agent import PositionAgent
    from runtime.session.models import CoinSession
    from execution.financial_layer import FinancialLayer
    from llm.provider import LLMProvider
    from models.asset import Asset
    from models.user_profile import UserProfile


class TypedSession:
    """Typed facade over ``session.get()`` / ``session.set()``.

    Each property documents the key name, expected type, and default.
    The backing store is the same ``InMemorySessionAdapter`` singleton,
    so typed and untyped access are interchangeable during migration.
    """

    __slots__ = ()

    # ------------------------------------------------------------------
    # User & Profile
    # ------------------------------------------------------------------

    @property
    def user_id(self) -> str | None:
        """Stable user identifier set at session start."""
        return session.get("user_id")

    @user_id.setter
    def user_id(self, value: str) -> None:
        session.set("user_id", value)

    @property
    def profile(self) -> UserProfile | None:
        """User trading profile (None before onboarding)."""
        return session.get("profile")

    @profile.setter
    def profile(self, value: UserProfile) -> None:
        session.set("profile", value)

    @property
    def chat_profile(self) -> str | None:
        """Chainlit chat profile name."""
        return session.get("chat_profile")

    @chat_profile.setter
    def chat_profile(self, value: str) -> None:
        session.set("chat_profile", value)

    @property
    def user_env(self) -> dict[str, Any]:
        """Client environment metadata."""
        return session.get("user_env") or {}

    @user_env.setter
    def user_env(self, value: dict[str, Any]) -> None:
        session.set("user_env", value)

    # ------------------------------------------------------------------
    # Asset & Trading State (flat keys, backward compat)
    # ------------------------------------------------------------------

    @property
    def asset(self) -> Asset | None:
        """Currently active asset."""
        return session.get("asset")

    @asset.setter
    def asset(self, value: Asset) -> None:
        session.set("asset", value)

    @property
    def positions(self) -> dict[str, Any]:
        """Open positions for active coin."""
        return session.get("positions") or {}

    @positions.setter
    def positions(self, value: dict[str, Any]) -> None:
        session.set("positions", value)

    @property
    def last_snapshot(self) -> Any:
        """Last analysis snapshot for active coin."""
        return session.get("last_snapshot")

    @last_snapshot.setter
    def last_snapshot(self, value: Any) -> None:
        session.set("last_snapshot", value)

    @property
    def pending_plan(self) -> Any:
        """Pending trade plan for active coin."""
        return session.get("pending_plan")

    @pending_plan.setter
    def pending_plan(self, value: Any) -> None:
        session.set("pending_plan", value)

    @property
    def trade_setups(self) -> dict[str, Any]:
        """Trade setups for active coin."""
        return session.get("trade_setups") or {}

    @trade_setups.setter
    def trade_setups(self, value: dict[str, Any]) -> None:
        session.set("trade_setups", value)

    # ------------------------------------------------------------------
    # Request / Flow / Process State (flat keys)
    # ------------------------------------------------------------------

    @property
    def request_state(self) -> dict[str, Any] | None:
        """Current request state for active coin."""
        return session.get("request_state")

    @request_state.setter
    def request_state(self, value: dict[str, Any] | None) -> None:
        session.set("request_state", value)

    @property
    def flow_state(self) -> dict[str, Any]:
        """Current flow state for active coin."""
        return session.get("flow_state") or {}

    @flow_state.setter
    def flow_state(self, value: dict[str, Any] | None) -> None:
        session.set("flow_state", value)

    @property
    def pipeline_summary(self) -> dict[str, Any] | None:
        """Last pipeline summary for active coin."""
        return session.get("pipeline_summary")

    @pipeline_summary.setter
    def pipeline_summary(self, value: dict[str, Any] | None) -> None:
        session.set("pipeline_summary", value)

    @property
    def request_asset_map(self) -> dict[str, str]:
        """Maps request_id → asset_symbol (guards cross-request bleed)."""
        return session.get("request_asset_map") or {}

    @request_asset_map.setter
    def request_asset_map(self, value: dict[str, str]) -> None:
        session.set("request_asset_map", value)

    @property
    def process_trace_map(self) -> dict[str, dict[str, Any]]:
        """Process trace data keyed by trace key."""
        return session.get("process_trace_map") or {}

    @process_trace_map.setter
    def process_trace_map(self, value: dict[str, dict[str, Any]]) -> None:
        session.set("process_trace_map", value)

    # ------------------------------------------------------------------
    # Per-Coin Dicts
    # ------------------------------------------------------------------

    @property
    def coin_sessions(self) -> dict[str, CoinSession]:
        """Registry of per-coin session objects."""
        return session.get("coin_sessions") or {}

    @coin_sessions.setter
    def coin_sessions(self, value: dict[str, CoinSession]) -> None:
        session.set("coin_sessions", value)

    # ------------------------------------------------------------------
    # Services / Agents
    # ------------------------------------------------------------------

    @property
    def llm(self) -> LLMProvider | None:
        """Active LLM provider for this session."""
        return session.get("llm")

    @llm.setter
    def llm(self, value: LLMProvider) -> None:
        session.set("llm", value)

    @property
    def trade_agent(self) -> BaseAgent | None:
        """Persona-based trading agent."""
        return session.get("trade_agent")

    @trade_agent.setter
    def trade_agent(self, value: BaseAgent) -> None:
        session.set("trade_agent", value)

    @property
    def position_agent(self) -> PositionAgent | None:
        """Position management agent."""
        return session.get("position_agent")

    @position_agent.setter
    def position_agent(self, value: PositionAgent) -> None:
        session.set("position_agent", value)

    @property
    def financial_layer(self) -> FinancialLayer | None:
        """Financial data layer client."""
        return session.get("financial_layer")

    @financial_layer.setter
    def financial_layer(self, value: FinancialLayer) -> None:
        session.set("financial_layer", value)

    # ------------------------------------------------------------------
    # Billing
    # ------------------------------------------------------------------

    @property
    def credit_ledger(self) -> list[dict[str, Any]]:
        """Credit transaction ledger."""
        return session.get("credit_ledger") or []

    @credit_ledger.setter
    def credit_ledger(self, value: list[dict[str, Any]]) -> None:
        session.set("credit_ledger", value)

    @property
    def billing_charge_keys(self) -> list[str]:
        """Idempotency keys for billing charges."""
        return session.get("billing_charge_keys") or []

    @billing_charge_keys.setter
    def billing_charge_keys(self, value: list[str]) -> None:
        session.set("billing_charge_keys", value)

    @property
    def billing_lock(self) -> asyncio.Lock | None:
        """Async lock for billing operations."""
        return session.get("billing_lock")

    @billing_lock.setter
    def billing_lock(self, value: asyncio.Lock) -> None:
        session.set("billing_lock", value)

    # ------------------------------------------------------------------
    # Misc
    # ------------------------------------------------------------------

    @property
    def trace_id(self) -> str:
        """Correlation ID for the current request context."""
        return session.get("trace_id") or "-"

    @trace_id.setter
    def trace_id(self, value: str) -> None:
        session.set("trace_id", value)

    @property
    def chat_mode(self) -> str:
        """Current chat mode (welcome, chat, etc.)."""
        return session.get("chat_mode") or "welcome"

    @chat_mode.setter
    def chat_mode(self, value: str) -> None:
        session.set("chat_mode", value)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

typed_session: TypedSession = TypedSession()

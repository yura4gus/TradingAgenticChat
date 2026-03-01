"""Session state management — global profile + per-coin context persistence.

In production these should migrate to Redis/Postgres; for now they live
in module-level dicts that survive tab switches within a single process.
"""

from __future__ import annotations

import os

import chainlit as cl

from agents.factory import create_agent
from agents.position_agent import PositionAgent
from credits.manager import CreditManager
from execution.financial_layer import FinancialLayer
from llm.factory import create_llm_provider
from llm.provider import LLMProvider
from mcp_bus.orchestrator import MCPOrchestrator
from models.asset import Asset
from models.user_profile import UserProfile
from templates.registry import TemplateRegistry

# ---------------------------------------------------------------------------
# Known assets (in production: from market data service)
# ---------------------------------------------------------------------------

KNOWN_ASSETS: dict[str, Asset] = {
    "ETH": Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT"),
    "BNB": Asset(symbol="BNB", name="BNB", chain="bsc", pair="BNB/USDT"),
    "BTC": Asset(symbol="BTC", name="Bitcoin", chain="bitcoin", pair="BTC/USDT"),
    "SOL": Asset(symbol="SOL", name="Solana", chain="solana", pair="SOL/USDT"),
    "ARB": Asset(symbol="ARB", name="Arbitrum", chain="ethereum", pair="ARB/USDT"),
}

# ---------------------------------------------------------------------------
# Singletons
# ---------------------------------------------------------------------------

credit_manager = CreditManager()
template_registry = TemplateRegistry()
mcp = MCPOrchestrator()

# ---------------------------------------------------------------------------
# Persistent storage (survives tab switches; in production use a database)
# ---------------------------------------------------------------------------

# Global user profile — set once during onboarding, reused across all tabs
_global_profile: UserProfile | None = None

# Per-coin context — preserves state when switching between asset tabs
# Structure: { "ETH": {"positions": {}, "last_snapshot": ..., "pending_plan": ...}, ... }
_coin_contexts: dict[str, dict] = {}


def save_coin_context(symbol: str | None = None) -> None:
    """Persist current session state for a coin.

    Called automatically after state mutations and before tab switches.
    If symbol is None, uses the current session asset.
    """
    if symbol is None:
        asset: Asset | None = cl.user_session.get("asset")
        if not asset:
            return
        symbol = asset.symbol
    _coin_contexts[symbol] = {
        "positions": cl.user_session.get("positions", {}),
        "last_snapshot": cl.user_session.get("last_snapshot"),
        "pending_plan": cl.user_session.get("pending_plan"),
    }


def restore_coin_context(symbol: str) -> None:
    """Restore per-coin state from persistent storage into session."""
    ctx = _coin_contexts.get(symbol, {})
    cl.user_session.set("positions", ctx.get("positions", {}))
    cl.user_session.set("last_snapshot", ctx.get("last_snapshot"))
    cl.user_session.set("pending_plan", ctx.get("pending_plan"))


def update_profile(profile: UserProfile) -> None:
    """Update profile in both session and persistent storage."""
    global _global_profile
    cl.user_session.set("profile", profile)
    _global_profile = profile


def get_global_profile() -> UserProfile | None:
    """Return the current global profile (or None if not onboarded yet)."""
    return _global_profile


# ---------------------------------------------------------------------------
# LLM Provider initialization
# ---------------------------------------------------------------------------


def create_llm() -> LLMProvider:
    """Create LLM provider from environment variables."""
    return create_llm_provider(
        provider_name=os.environ.get("LLM_PROVIDER", "auto"),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        qwen_api_key=os.environ.get("QWEN_API_KEY", "not-needed"),
        qwen_base_url=os.environ.get("QWEN_BASE_URL", ""),
        qwen_model=os.environ.get("QWEN_MODEL", "qwen3:8b"),
    )


# ---------------------------------------------------------------------------
# Session initialization helpers
# ---------------------------------------------------------------------------


def init_session_services(asset: Asset) -> None:
    """Initialize session-scoped services (LLM, agents, financial layer)."""
    llm = create_llm()
    cl.user_session.set("llm", llm)
    cl.user_session.set("asset", asset)
    cl.user_session.set("chat_mode", "welcome")
    cl.user_session.set("position_agent", PositionAgent())
    cl.user_session.set(
        "financial_layer",
        FinancialLayer(
            base_url=os.environ.get("FINANCIAL_LAYER_URL", ""),
            api_key=os.environ.get("FINANCIAL_LAYER_API_KEY", ""),
        ),
    )


def init_agent(profile: UserProfile) -> None:
    """Create persona-based agent from profile and store in session."""
    llm = cl.user_session.get("llm")
    agent = create_agent(profile, llm=llm)
    cl.user_session.set("trade_agent", agent)

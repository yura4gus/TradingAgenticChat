"""Session state management — per-user profile + per-coin context persistence.

Uses a pluggable ``StorageBackend`` for state storage:
  - ``MemoryBackend`` — in-process dicts (default when REDIS_URL is not set)
  - ``RedisBackend``  — Redis (when REDIS_URL is set)

PostgreSQL persistence is layered on top via ``chat.database``:
  - Profiles are saved to Postgres on update and loaded on session start
  - Credits are synced to Postgres after each spend
  - Chat history is appended per-message

The public API (``update_profile``, ``save_coin_context``, etc.) remains
synchronous-looking but internally awaits the async storage backend.
Chainlit's ``@cl.on_message`` and ``@cl.on_chat_start`` handlers are
already async, so this is transparent.
"""

from __future__ import annotations

import asyncio
import os

import chainlit as cl

from agents.factory import create_agent
from agents.position_agent import PositionAgent
from chat.coin_session import CoinSession
from chat.database import close_database, get_database
from chat.storage import StorageBackend, create_backend
from credits.manager import CreditManager
from execution.financial_layer import FinancialLayer
from llm.factory import create_llm_provider
from llm.provider import LLMProvider
from logging_config import get_logger
from mcp_bus.orchestrator import MCPOrchestrator
from models.asset import Asset
from models.user_profile import UserProfile
from templates.registry import TemplateRegistry

logger = get_logger(__name__)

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

# Re-export from config so other modules can import from here
from trading_chat.config import DEFAULT_ASSET_SYMBOL  # noqa: E402, F401

# ---------------------------------------------------------------------------
# Singletons (stateless, safe to share across users)
# ---------------------------------------------------------------------------

credit_manager = CreditManager()
template_registry = TemplateRegistry()
mcp = MCPOrchestrator()

# Attach LLM research provider to MCP at module load if a real LLM is available
_llm_research_attached = False

# ---------------------------------------------------------------------------
# Storage backend (selected by REDIS_URL env var)
# ---------------------------------------------------------------------------

_backend: StorageBackend = create_backend()

# Rate limiter config (read once at startup)
_RATE_LIMIT_MAX = int(os.environ.get("RATE_LIMIT_MAX_REQUESTS", "10"))
_RATE_LIMIT_WINDOW = float(os.environ.get("RATE_LIMIT_WINDOW_SECONDS", "60"))

# Per-coin async locks to prevent concurrent save/restore race conditions
_coin_locks: dict[tuple[str, str], asyncio.Lock] = {}


def _get_coin_lock(symbol: str) -> asyncio.Lock:
    """Lazily create and return an asyncio.Lock for (user_id, symbol)."""
    user_id = _get_user_id()
    key = (user_id, symbol.upper())
    if key not in _coin_locks:
        _coin_locks[key] = asyncio.Lock()
    return _coin_locks[key]


# ---------------------------------------------------------------------------
# Legacy sync compatibility shims
# ---------------------------------------------------------------------------
# The old API exposed a synchronous `SessionStore` and `RateLimiter`.
# Some tests and non-async code may still reference them.
# These shims provide backward compatibility.


class _LegacyRateLimiter:
    """Sync-compatible rate limiter wrapper.

    In async context (Chainlit handlers), use ``rate_limit_allowed()`` instead.
    This shim exists only for backward-compatible smoke tests.
    """

    def is_allowed(self, user_id: str) -> bool:
        """Synchronous check — always returns True (stub for legacy callers).

        The real rate limiting happens via the async ``rate_limit_allowed()``
        function, which uses the storage backend.  This sync shim cannot
        safely call async code, so it always permits the request.
        """
        return True

    def cleanup_user(self, user_id: str) -> None:
        """No-op in sync context — cleanup handled by async cleanup_session."""


# Backward-compatible rate_limiter instance
rate_limiter = _LegacyRateLimiter()


# ---------------------------------------------------------------------------
# Helpers to derive user_id from the current Chainlit session
# ---------------------------------------------------------------------------


def _get_user_id() -> str:
    """Return a stable user_id for the current Chainlit session."""
    try:
        uid = cl.user_session.get("user_id")
        if uid:
            return uid
        user = cl.user_session.get("user")
        if user and hasattr(user, "identifier"):
            return user.identifier
    except Exception:
        pass
    return "anon"


# ---------------------------------------------------------------------------
# Public API — async functions for Chainlit handlers
# ---------------------------------------------------------------------------


async def rate_limit_allowed(user_id: str) -> bool:
    """Check if a user's request is within rate limits.

    Uses the storage backend (Redis sorted set in production,
    in-memory list in development).
    """
    return await _backend.rate_limit_check(user_id, _RATE_LIMIT_MAX, _RATE_LIMIT_WINDOW)


def get_coin_session(symbol: str) -> CoinSession:
    """Return the CoinSession for *symbol*, creating it lazily if needed.

    All CoinSessions are stored in ``cl.user_session["coin_sessions"]``.
    """
    symbol = symbol.upper()
    sessions: dict[str, CoinSession] = cl.user_session.get("coin_sessions") or {}
    if symbol not in sessions:
        sessions[symbol] = CoinSession(symbol=symbol)
        cl.user_session.set("coin_sessions", sessions)
    return sessions[symbol]


def get_active_coin_session() -> CoinSession:
    """Return the CoinSession for the currently active asset.

    Falls back to creating a session for ``DEFAULT_ASSET_SYMBOL`` if no
    asset is set in the Chainlit session.
    """
    asset: Asset | None = cl.user_session.get("asset")
    symbol = asset.symbol if asset else DEFAULT_ASSET_SYMBOL
    return get_coin_session(symbol)


def _sync_coin_session_to_flat(cs: CoinSession) -> None:
    """Sync CoinSession fields into flat cl.user_session keys.

    This backward-compatibility shim keeps existing handler code working
    while we incrementally migrate callers to use CoinSession directly.
    """
    cl.user_session.set("positions", cs.positions)
    cl.user_session.set("last_snapshot", cs.last_snapshot)
    cl.user_session.set("pending_plan", cs.pending_plan)
    cl.user_session.set("trade_setups", cs.trade_setups)
    cl.user_session.set("request_state", cs.request_state)
    cl.user_session.set("flow_state", cs.flow_state)
    cl.user_session.set("pipeline_summary", cs.pipeline_summary)

    # Keep legacy by_coin dicts in sync for any code that still reads them
    _sync_by_coin_dict("request_states_by_coin", cs.symbol, cs.request_state)
    _sync_by_coin_dict("flow_states_by_coin", cs.symbol, cs.flow_state)
    _sync_by_coin_dict("setup_states_by_coin", cs.symbol, cs.setup_state)
    _sync_by_coin_dict("state_events_by_coin", cs.symbol, cs.state_events)
    # Pipeline summaries are a list
    summaries_by_coin = cl.user_session.get("pipeline_summaries_by_coin", {}) or {}
    summaries_by_coin[cs.symbol] = cs.pipeline_summaries
    cl.user_session.set("pipeline_summaries_by_coin", summaries_by_coin)


def _sync_by_coin_dict(key: str, symbol: str, value: object) -> None:
    """Helper to update a single by_coin dict entry."""
    by_coin = cl.user_session.get(key, {}) or {}
    by_coin[symbol] = value
    cl.user_session.set(key, by_coin)


def _sync_flat_to_coin_session(cs: CoinSession) -> None:
    """Capture flat cl.user_session keys back into the CoinSession.

    Called before saving, so any state written by legacy code (which still
    uses flat keys) is captured into the CoinSession object.
    """
    active_asset: Asset | None = cl.user_session.get("asset")
    is_active = bool(active_asset and active_asset.symbol == cs.symbol)
    if is_active:
        cs.positions = cl.user_session.get("positions", {}) or {}
        cs.last_snapshot = cl.user_session.get("last_snapshot")
        cs.pending_plan = cl.user_session.get("pending_plan")
        cs.trade_setups = cl.user_session.get("trade_setups", {}) or {}

    # Always sync by_coin state (handlers update these directly)
    by_coin_keys = {
        "request_states_by_coin": "request_state",
        "flow_states_by_coin": "flow_state",
        "setup_states_by_coin": "setup_state",
    }
    for by_coin_key, attr in by_coin_keys.items():
        by_coin = cl.user_session.get(by_coin_key, {}) or {}
        if cs.symbol in by_coin:
            setattr(cs, attr, by_coin[cs.symbol])

    events_by_coin = cl.user_session.get("state_events_by_coin", {}) or {}
    if cs.symbol in events_by_coin:
        cs.state_events = events_by_coin[cs.symbol]

    summaries_by_coin = cl.user_session.get("pipeline_summaries_by_coin", {}) or {}
    if cs.symbol in summaries_by_coin:
        cs.pipeline_summaries = summaries_by_coin[cs.symbol]


async def save_coin_context(symbol: str | None = None) -> None:
    """Persist current session state for a coin via CoinSession."""
    if symbol is None:
        asset: Asset | None = cl.user_session.get("asset")
        if not asset:
            return
        symbol = asset.symbol

    async with _get_coin_lock(symbol):
        cs = get_coin_session(symbol)
        # Pull latest state from flat keys into CoinSession
        _sync_flat_to_coin_session(cs)
        await _backend.save_coin_context(_get_user_id(), symbol, cs.to_dict())


async def restore_coin_context(symbol: str) -> None:
    """Restore per-coin state from storage into session via CoinSession."""
    async with _get_coin_lock(symbol):
        ctx = await _backend.restore_coin_context(_get_user_id(), symbol)
        cs = CoinSession.from_dict(symbol, ctx)

        # Store in the sessions registry
        sessions: dict[str, CoinSession] = cl.user_session.get("coin_sessions") or {}
        sessions[symbol] = cs
        cl.user_session.set("coin_sessions", sessions)

        # Sync to flat keys for backward compatibility
        _sync_coin_session_to_flat(cs)


async def update_profile(profile: UserProfile) -> None:
    """Update profile in session, storage backend, and PostgreSQL."""
    user_id = _get_user_id()
    cl.user_session.set("profile", profile)
    await _backend.set_profile(user_id, profile)

    # Persist to PostgreSQL (if configured)
    db = await get_database()
    if db:
        try:
            await db.save_profile(user_id, profile)
            await db.save_credits(
                user_id,
                credits_balance=profile.credits_balance,
                subscription_tier=profile.subscription_tier.value,
                deposit_amount_usd=profile.deposit_amount_usd,
            )
        except Exception:
            logger.warning("Failed to persist profile to PostgreSQL for %s", user_id)


async def get_global_profile() -> UserProfile | None:
    """Return the current user's profile (or None if not onboarded).

    Checks in order: Chainlit session → storage backend → PostgreSQL.
    """
    # 1. Check Chainlit session (fastest)
    try:
        profile = cl.user_session.get("profile")
        if profile:
            return profile
    except Exception:
        pass

    user_id = _get_user_id()

    # 2. Check storage backend (Redis or memory)
    profile = await _backend.get_profile(user_id)
    if profile:
        return profile

    # 3. Check PostgreSQL (if configured)
    db = await get_database()
    if db:
        try:
            profile = await db.load_profile(user_id)
            if profile:
                # Hydrate into storage backend for faster subsequent access
                await _backend.set_profile(user_id, profile)
                return profile
        except Exception:
            logger.warning("Failed to load profile from PostgreSQL for %s", user_id)

    return None


async def cleanup_session() -> None:
    """Remove all ephemeral data for the current user.

    Called on ``@cl.on_chat_end``.  Does NOT delete the profile from
    PostgreSQL — it persists across sessions.
    """
    uid = _get_user_id()
    await _backend.cleanup_user(uid)


async def shutdown_storage() -> None:
    """Graceful shutdown — close storage backend and database connections."""
    await _backend.close()
    await close_database()
    logger.info("Storage backends closed")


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


def _attach_llm_research(llm: LLMProvider) -> None:
    """Attach LLM research provider to the global MCP orchestrator once."""
    global _llm_research_attached
    if _llm_research_attached:
        return
    if llm.name == "demo":
        return
    try:
        from llm.research import LLMResearchProvider

        mcp.attach_llm_research(LLMResearchProvider(llm))
        _llm_research_attached = True
    except Exception as exc:
        logger.warning("Failed to attach LLM research provider: %s", exc)


def init_session_services(asset: Asset) -> None:
    """Initialize session-scoped services (LLM, agents, financial layer)."""
    llm = create_llm()
    cl.user_session.set("llm", llm)
    cl.user_session.set("asset", asset)
    cl.user_session.set("chat_mode", "welcome")
    cl.user_session.set("position_agent", PositionAgent())

    # Initialize coin_sessions registry and active CoinSession
    if cl.user_session.get("coin_sessions") is None:
        cl.user_session.set("coin_sessions", {})
    cs = get_coin_session(asset.symbol)
    # Sync flat keys from CoinSession for backward compatibility
    if cl.user_session.get("trade_setups") is None:
        cl.user_session.set("trade_setups", cs.trade_setups)

    cl.user_session.set(
        "financial_layer",
        FinancialLayer(
            base_url=os.environ.get("FINANCIAL_LAYER_URL", ""),
            api_key=os.environ.get("FINANCIAL_LAYER_API_KEY", ""),
        ),
    )
    # Attach LLM research to MCP (once, on first real LLM session)
    _attach_llm_research(llm)


def init_agent(profile: UserProfile) -> None:
    """Create persona-based agent from profile and store in session."""
    llm = cl.user_session.get("llm")
    agent = create_agent(profile, llm=llm)
    cl.user_session.set("trade_agent", agent)

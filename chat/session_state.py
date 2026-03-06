"""Session state management — per-user profile + per-coin context persistence.

Uses a thread-safe ``SessionStore`` keyed by ``user_id`` so that multiple
concurrent users never share state.  In production swap the in-memory dicts
for Redis / Postgres; the public API stays the same.
"""

from __future__ import annotations

import logging
import os
import threading
import time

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

logger = logging.getLogger(__name__)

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
# Singletons (stateless, safe to share across users)
# ---------------------------------------------------------------------------

credit_manager = CreditManager()
template_registry = TemplateRegistry()
mcp = MCPOrchestrator()


# ---------------------------------------------------------------------------
# Thread-safe per-user session store
# ---------------------------------------------------------------------------


class SessionStore:
    """Thread-safe storage for per-user profiles and per-coin contexts.

    Each user (identified by ``user_id``) gets an isolated bucket so that
    two concurrent connections never read/write each other's data.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # {user_id: UserProfile}
        self._profiles: dict[str, UserProfile] = {}
        # {user_id: {symbol: {positions, last_snapshot, pending_plan}}}
        self._coin_contexts: dict[str, dict[str, dict]] = {}

    # -- profiles ----------------------------------------------------------

    def get_profile(self, user_id: str) -> UserProfile | None:
        with self._lock:
            return self._profiles.get(user_id)

    def set_profile(self, user_id: str, profile: UserProfile) -> None:
        with self._lock:
            self._profiles[user_id] = profile

    # -- coin contexts -----------------------------------------------------

    def save_coin_context(self, user_id: str, symbol: str, ctx: dict) -> None:
        with self._lock:
            self._coin_contexts.setdefault(user_id, {})[symbol] = ctx

    def restore_coin_context(self, user_id: str, symbol: str) -> dict:
        with self._lock:
            return self._coin_contexts.get(user_id, {}).get(symbol, {})

    # -- cleanup -----------------------------------------------------------

    def cleanup_user(self, user_id: str) -> None:
        """Remove all data for a disconnected user."""
        with self._lock:
            self._profiles.pop(user_id, None)
            self._coin_contexts.pop(user_id, None)
            logger.info("Cleaned up session store for user %s", user_id)

    # -- introspection (tests) ---------------------------------------------

    @property
    def profiles(self) -> dict[str, UserProfile]:
        return self._profiles

    @property
    def coin_contexts(self) -> dict[str, dict[str, dict]]:
        return self._coin_contexts


class RateLimiter:
    """Simple per-user sliding-window rate limiter.

    Tracks timestamps of recent requests per user_id.
    Thread-safe via a lock.

    Args:
        max_requests: Maximum requests allowed in the window.
        window_seconds: Sliding window duration in seconds.
    """

    def __init__(self, max_requests: int = 10, window_seconds: float = 60.0) -> None:
        self._max = max_requests
        self._window = window_seconds
        self._lock = threading.Lock()
        self._buckets: dict[str, list[float]] = {}

    def is_allowed(self, user_id: str) -> bool:
        """Return True if the user is within rate limits, and record the request."""
        now = time.monotonic()
        with self._lock:
            timestamps = self._buckets.get(user_id, [])
            # Prune old entries outside the window
            cutoff = now - self._window
            timestamps = [t for t in timestamps if t > cutoff]

            if len(timestamps) >= self._max:
                self._buckets[user_id] = timestamps
                return False

            timestamps.append(now)
            self._buckets[user_id] = timestamps
            return True

    def cleanup_user(self, user_id: str) -> None:
        """Remove rate limit data for a disconnected user."""
        with self._lock:
            self._buckets.pop(user_id, None)


# Module-level singletons
_store = SessionStore()
# Rate limiter — configurable via environment variables
rate_limiter = RateLimiter(
    max_requests=int(os.environ.get("RATE_LIMIT_MAX_REQUESTS", "10")),
    window_seconds=float(os.environ.get("RATE_LIMIT_WINDOW_SECONDS", "60")),
)


# ---------------------------------------------------------------------------
# Helpers to derive user_id from the current Chainlit session
# ---------------------------------------------------------------------------


def _get_user_id() -> str:
    """Return a stable user_id for the current Chainlit session.

    Falls back to ``"anon"`` when running outside a real Chainlit context
    (e.g. in tests that don't set a user).
    """
    try:
        uid = cl.user_session.get("user_id")
        if uid:
            return uid
        # Chainlit populates cl.user_session.get("user") on auth-enabled setups
        user = cl.user_session.get("user")
        if user and hasattr(user, "identifier"):
            return user.identifier
    except Exception:
        pass
    return "anon"


# ---------------------------------------------------------------------------
# Public API — drop-in replacements for the old module-level functions
# ---------------------------------------------------------------------------


def save_coin_context(symbol: str | None = None) -> None:
    """Persist current session state for a coin.

    Called automatically after state mutations and before tab switches.
    If *symbol* is ``None``, uses the current session asset.
    """
    if symbol is None:
        asset: Asset | None = cl.user_session.get("asset")
        if not asset:
            return
        symbol = asset.symbol

    ctx = {
        "positions": cl.user_session.get("positions", {}),
        "last_snapshot": cl.user_session.get("last_snapshot"),
        "pending_plan": cl.user_session.get("pending_plan"),
    }
    _store.save_coin_context(_get_user_id(), symbol, ctx)


def restore_coin_context(symbol: str) -> None:
    """Restore per-coin state from persistent storage into session."""
    ctx = _store.restore_coin_context(_get_user_id(), symbol)
    cl.user_session.set("positions", ctx.get("positions", {}))
    cl.user_session.set("last_snapshot", ctx.get("last_snapshot"))
    cl.user_session.set("pending_plan", ctx.get("pending_plan"))


def update_profile(profile: UserProfile) -> None:
    """Update profile in both session and persistent storage."""
    cl.user_session.set("profile", profile)
    _store.set_profile(_get_user_id(), profile)


def get_global_profile() -> UserProfile | None:
    """Return the current user's profile (or ``None`` if not onboarded)."""
    return _store.get_profile(_get_user_id())


def cleanup_session() -> None:
    """Remove all stored data for the current user.  Called on ``@cl.on_chat_end``."""
    uid = _get_user_id()
    _store.cleanup_user(uid)
    rate_limiter.cleanup_user(uid)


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

"""Runtime session management — adapter, state, models, and typed bindings.

Canonical location for all session/state concerns.
"""

from runtime.session.adapter import (
    SessionAdapter,
    InMemorySessionAdapter,
    bind_sid,
    unbind_sid,
    get_current_sid,
    session,
)
from runtime.session.models import CoinSession, ContextSession
from runtime.session.state import (
    KNOWN_ASSETS,
    DEFAULT_ASSET_SYMBOL,
    credit_manager,
    template_registry,
    mcp,
    rate_limiter,
    rate_limit_allowed,
    get_coin_session,
    get_active_coin_session,
    save_coin_context,
    restore_coin_context,
    update_profile,
    get_global_profile,
    cleanup_session,
    shutdown_storage,
    create_llm,
    init_session_services,
    init_agent,
)

__all__ = [
    # adapter
    "SessionAdapter",
    "InMemorySessionAdapter",
    "bind_sid",
    "unbind_sid",
    "get_current_sid",
    "session",
    # models
    "CoinSession",
    "ContextSession",
    # state
    "KNOWN_ASSETS",
    "DEFAULT_ASSET_SYMBOL",
    "credit_manager",
    "template_registry",
    "mcp",
    "rate_limiter",
    "rate_limit_allowed",
    "get_coin_session",
    "get_active_coin_session",
    "save_coin_context",
    "restore_coin_context",
    "update_profile",
    "get_global_profile",
    "cleanup_session",
    "shutdown_storage",
    "create_llm",
    "init_session_services",
    "init_agent",
]

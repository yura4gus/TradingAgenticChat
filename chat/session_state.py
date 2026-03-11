"""Backward-compatible re-export shim.

Canonical location: ``runtime.session.state``

All public symbols are re-exported here so existing imports continue to work.
New code should import from ``runtime.session.state`` directly.
"""

from runtime.session.state import (  # noqa: F401
    DEFAULT_ASSET_SYMBOL,
    KNOWN_ASSETS,
    cleanup_session,
    create_llm,
    credit_manager,
    get_active_coin_session,
    get_coin_session,
    get_global_profile,
    init_agent,
    init_session_services,
    mcp,
    rate_limit_allowed,
    rate_limiter,
    restore_coin_context,
    save_coin_context,
    shutdown_storage,
    template_registry,
    update_profile,
)

__all__ = [
    "DEFAULT_ASSET_SYMBOL",
    "KNOWN_ASSETS",
    "cleanup_session",
    "create_llm",
    "credit_manager",
    "get_active_coin_session",
    "get_coin_session",
    "get_global_profile",
    "init_agent",
    "init_session_services",
    "mcp",
    "rate_limit_allowed",
    "rate_limiter",
    "restore_coin_context",
    "save_coin_context",
    "shutdown_storage",
    "template_registry",
    "update_profile",
]

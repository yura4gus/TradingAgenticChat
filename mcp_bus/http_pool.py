"""Shared httpx connection pool singleton.

All outbound HTTP calls in the MCP bus and price fetcher modules should use
``get_client()`` instead of creating ephemeral ``httpx.AsyncClient`` instances.

This avoids:
  - TCP connection churn (new TLS handshake per request)
  - Socket exhaustion under load
  - Redundant DNS lookups

The pool is created lazily on first use and closed via ``close_pool()``
during application shutdown.
"""

from __future__ import annotations

import httpx

from logging_config import get_logger

logger = get_logger(__name__)

# Module-level singleton
_client: httpx.AsyncClient | None = None

# Default pool limits — generous enough for parallel MCP + market data calls
_POOL_LIMITS = httpx.Limits(
    max_connections=50,
    max_keepalive_connections=20,
    keepalive_expiry=30,
)

_TIMEOUT = httpx.Timeout(
    connect=5.0,
    read=15.0,
    write=5.0,
    pool=10.0,
)


def get_client() -> httpx.AsyncClient:
    """Return the shared ``httpx.AsyncClient`` singleton.

    Creates the client lazily on first call.  Thread-safe in asyncio
    (single event loop).
    """
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            limits=_POOL_LIMITS,
            timeout=_TIMEOUT,
            follow_redirects=True,
            http2=False,  # h2 not needed for public REST APIs
        )
        logger.info("httpx connection pool created (max_conn=%d)", _POOL_LIMITS.max_connections)
    return _client


async def close_pool() -> None:
    """Close the shared connection pool.  Call during app shutdown."""
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
        logger.info("httpx connection pool closed")
    _client = None

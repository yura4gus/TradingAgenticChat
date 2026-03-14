"""Storage backends for session state, rate limiting, and profiles.

Two implementations:
  - ``MemoryBackend``  — in-process dicts (default, tests, local dev)
  - ``RedisBackend``   — Redis (production, multi-instance deployments)

Selection is controlled by the ``REDIS_URL`` environment variable:
  - If set → ``RedisBackend``
  - If empty/missing → ``MemoryBackend``

The public API is identical; callers interact through the abstract
``StorageBackend`` interface.
"""

from __future__ import annotations

import json
import os
import threading
import time
from abc import ABC, abstractmethod
from typing import Any

from logging_config import get_logger
from models.user_profile import UserProfile

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Abstract interface
# ---------------------------------------------------------------------------


class StorageBackend(ABC):
    """Abstract session/state storage backend."""

    # -- profiles ----------------------------------------------------------

    @abstractmethod
    async def get_profile(self, user_id: str) -> UserProfile | None:
        """Retrieve a user profile by user_id."""

    @abstractmethod
    async def set_profile(self, user_id: str, profile: UserProfile) -> None:
        """Persist a user profile."""

    # -- coin contexts (ephemeral session data) ----------------------------

    @abstractmethod
    async def save_coin_context(self, user_id: str, symbol: str, ctx: dict) -> None:
        """Cache per-coin session context (positions, snapshot, pending plan)."""

    @abstractmethod
    async def restore_coin_context(self, user_id: str, symbol: str) -> dict:
        """Restore cached per-coin session context."""

    # -- rate limiting -----------------------------------------------------

    @abstractmethod
    async def rate_limit_check(
        self, user_id: str, max_requests: int, window_seconds: float
    ) -> bool:
        """Return True if the request is allowed, False if rate-limited."""

    # -- cleanup -----------------------------------------------------------

    @abstractmethod
    async def cleanup_user(self, user_id: str) -> None:
        """Remove all ephemeral data for a disconnected user."""

    # -- distributed locks -------------------------------------------------

    async def acquire_lock(
        self, key: str, ttl_seconds: int = 30
    ) -> str | None:
        """Attempt to acquire a distributed lock. Returns lock_id on success, None on failure.

        Override in backends that support distributed locking (e.g. Redis SETNX).
        In-memory backend always succeeds (single-instance only).
        """
        return "memory-lock"

    async def release_lock(self, key: str, lock_id: str) -> bool:
        """Release a distributed lock. Returns True if released successfully."""
        return True

    # -- lifecycle ---------------------------------------------------------

    async def close(self) -> None:
        """Close connections. Override in backends that hold resources."""


# ---------------------------------------------------------------------------
# In-memory implementation (default / tests)
# ---------------------------------------------------------------------------


class MemoryBackend(StorageBackend):
    """Thread-safe in-memory storage.  Suitable for single-instance and tests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._profiles: dict[str, UserProfile] = {}
        self._coin_contexts: dict[str, dict[str, dict]] = {}
        self._rate_buckets: dict[str, list[float]] = {}

    async def get_profile(self, user_id: str) -> UserProfile | None:
        with self._lock:
            return self._profiles.get(user_id)

    async def set_profile(self, user_id: str, profile: UserProfile) -> None:
        with self._lock:
            self._profiles[user_id] = profile

    async def save_coin_context(self, user_id: str, symbol: str, ctx: dict) -> None:
        with self._lock:
            self._coin_contexts.setdefault(user_id, {})[symbol] = ctx

    async def restore_coin_context(self, user_id: str, symbol: str) -> dict:
        with self._lock:
            return self._coin_contexts.get(user_id, {}).get(symbol, {})

    async def rate_limit_check(
        self, user_id: str, max_requests: int, window_seconds: float
    ) -> bool:
        now = time.monotonic()
        with self._lock:
            timestamps = self._rate_buckets.get(user_id, [])
            cutoff = now - window_seconds
            timestamps = [t for t in timestamps if t > cutoff]
            if len(timestamps) >= max_requests:
                self._rate_buckets[user_id] = timestamps
                return False
            timestamps.append(now)
            self._rate_buckets[user_id] = timestamps
            return True

    async def cleanup_user(self, user_id: str) -> None:
        with self._lock:
            self._profiles.pop(user_id, None)
            self._coin_contexts.pop(user_id, None)
            self._rate_buckets.pop(user_id, None)
            logger.info("Memory backend: cleaned up user %s", user_id)


# ---------------------------------------------------------------------------
# Redis implementation (production)
# ---------------------------------------------------------------------------


class RedisBackend(StorageBackend):
    """Redis-backed storage for multi-instance deployments.

    Key schema:
        chat:profile:{user_id}      → JSON (UserProfile)
        chat:ctx:{user_id}:{symbol}  → JSON (coin context dict)
        chat:rate:{user_id}          → sorted set (timestamps)

    All ephemeral keys have a TTL of ``session_ttl`` seconds (default 24h).
    Profile keys are persistent (no TTL) — they are the source of truth
    until PostgreSQL persistence is added.
    """

    def __init__(self, redis_url: str, session_ttl: int = 86400) -> None:
        try:
            import redis.asyncio as aioredis
        except ImportError as exc:
            raise ImportError(
                "redis[hiredis] package is required for RedisBackend. "
                "Install with: pip install 'redis[hiredis]>=5.0'"
            ) from exc

        self._redis = aioredis.from_url(
            redis_url,
            decode_responses=True,
            max_connections=20,
        )
        self._ttl = session_ttl
        logger.info("Redis backend initialized: %s", redis_url.split("@")[-1])

    # -- helpers -----------------------------------------------------------

    def _profile_key(self, user_id: str) -> str:
        return f"chat:profile:{user_id}"

    def _ctx_key(self, user_id: str, symbol: str) -> str:
        return f"chat:ctx:{user_id}:{symbol}"

    def _rate_key(self, user_id: str) -> str:
        return f"chat:rate:{user_id}"

    # -- profiles ----------------------------------------------------------

    async def get_profile(self, user_id: str) -> UserProfile | None:
        data = await self._redis.get(self._profile_key(user_id))
        if data is None:
            return None
        try:
            return UserProfile.model_validate_json(data)
        except Exception:
            logger.warning("Failed to parse profile for %s, returning None", user_id)
            return None

    async def set_profile(self, user_id: str, profile: UserProfile) -> None:
        key = self._profile_key(user_id)
        await self._redis.set(key, profile.model_dump_json())
        # Profiles are persistent — no TTL

    # -- coin contexts -----------------------------------------------------

    async def save_coin_context(self, user_id: str, symbol: str, ctx: dict) -> None:
        key = self._ctx_key(user_id, symbol)
        await self._redis.set(key, json.dumps(ctx, default=str), ex=self._ttl)

    async def restore_coin_context(self, user_id: str, symbol: str) -> dict:
        key = self._ctx_key(user_id, symbol)
        data = await self._redis.get(key)
        if data is None:
            return {}
        try:
            return json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return {}

    # -- rate limiting (Redis sorted set sliding window) -------------------

    async def rate_limit_check(
        self, user_id: str, max_requests: int, window_seconds: float
    ) -> bool:
        key = self._rate_key(user_id)
        now = time.time()
        cutoff = now - window_seconds

        pipe = self._redis.pipeline()
        # Remove expired entries
        pipe.zremrangebyscore(key, "-inf", cutoff)
        # Count remaining
        pipe.zcard(key)
        # Add current request
        pipe.zadd(key, {str(now): now})
        # Set TTL on the key
        pipe.expire(key, int(window_seconds) + 1)
        results = await pipe.execute()

        current_count = results[1]
        return current_count < max_requests

    # -- cleanup -----------------------------------------------------------

    async def cleanup_user(self, user_id: str) -> None:
        # Delete ephemeral keys (contexts, rate limit)
        # Profile is NOT deleted — it persists across sessions
        pattern = f"chat:ctx:{user_id}:*"
        keys_to_delete: list[str] = []

        async for key in self._redis.scan_iter(match=pattern, count=100):
            keys_to_delete.append(key)

        rate_key = self._rate_key(user_id)
        keys_to_delete.append(rate_key)

        if keys_to_delete:
            await self._redis.delete(*keys_to_delete)

        logger.info("Redis backend: cleaned up ephemeral data for user %s", user_id)

    # -- distributed locks (SETNX pattern) --------------------------------

    def _lock_key(self, key: str) -> str:
        return f"chat:lock:{key}"

    async def acquire_lock(
        self, key: str, ttl_seconds: int = 30
    ) -> str | None:
        """Acquire a distributed lock using Redis SETNX.

        Returns a unique lock_id on success, None if the lock is already held.
        The lock auto-expires after ``ttl_seconds`` to prevent deadlocks.
        """
        import uuid as _uuid

        lock_id = _uuid.uuid4().hex
        acquired = await self._redis.set(
            self._lock_key(key), lock_id, nx=True, ex=ttl_seconds
        )
        if acquired:
            return lock_id
        return None

    async def release_lock(self, key: str, lock_id: str) -> bool:
        """Release a lock only if we still own it (compare-and-delete)."""
        lua_script = """
        if redis.call("get", KEYS[1]) == ARGV[1] then
            return redis.call("del", KEYS[1])
        else
            return 0
        end
        """
        result = await self._redis.eval(lua_script, 1, self._lock_key(key), lock_id)
        return bool(result)

    # -- lifecycle ---------------------------------------------------------

    async def close(self) -> None:
        await self._redis.aclose()
        logger.info("Redis backend connection closed")


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


def _serializable(obj: Any) -> str:
    """Fallback serializer for JSON encoding non-standard types."""
    return str(obj)


def create_backend() -> StorageBackend:
    """Create the appropriate storage backend based on environment.

    If ``REDIS_URL`` is set → ``RedisBackend``
    Otherwise → ``MemoryBackend`` (with production warning)
    """
    redis_url = os.environ.get("REDIS_URL", "").strip()

    if redis_url:
        logger.info("Using Redis storage backend")
        return RedisBackend(redis_url)

    env = os.environ.get("ENV", os.environ.get("NODE_ENV", "development")).strip().lower()
    if env in ("production", "prod", "staging"):
        logger.warning(
            "In-memory storage backend in %s mode — data will be lost on restart. "
            "Set REDIS_URL for persistent, multi-instance storage.",
            env,
        )
    else:
        logger.info("Using in-memory storage backend (set REDIS_URL for Redis)")
    return MemoryBackend()

"""Feature flags system — env vars with optional Redis override.

Usage::

    from chat.feature_flags import flags

    if flags.is_enabled("live_execution"):
        await execute_trade(plan)
    else:
        await bus.send_message("Live execution is disabled.")

Flag resolution order:
  1. Redis key ``ff:{flag_name}`` (if Redis backend is available)
  2. Environment variable ``FF_{FLAG_NAME}`` (uppercased)
  3. Default value from ``_DEFAULTS``

All flags default to ``False`` unless listed in ``_DEFAULTS``.
"""

from __future__ import annotations

import os
from typing import Any

from logging_config import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Default flag values
# ---------------------------------------------------------------------------

_DEFAULTS: dict[str, bool] = {
    "live_execution": False,
    "jinja2_widgets": False,
    "llm_queue": False,
    "detailed_cost_breakdown": True,
    "process_flow_v2": True,
    "whale_alerts": False,
    "debug_state_events": False,
    "legacy_chat_history_dual_write": False,
}


def _parse_bool(value: str) -> bool:
    """Parse a string to a boolean."""
    return value.strip().lower() in ("1", "true", "yes", "on")


class FeatureFlags:
    """Feature flag manager with env + Redis layering."""

    def __init__(self) -> None:
        self._overrides: dict[str, bool] = {}
        self._redis: Any = None

    def attach_redis(self, redis_client: Any) -> None:
        """Attach a Redis client for dynamic flag overrides.

        Call this after storage backend initialization if Redis is available.
        """
        self._redis = redis_client
        logger.info("Feature flags: Redis backend attached")

    def is_enabled(self, flag_name: str) -> bool:
        """Check if a feature flag is enabled.

        Resolution: local override → Redis → env var → default.
        """
        # 1. Local override (for tests)
        if flag_name in self._overrides:
            return self._overrides[flag_name]

        # 2. Redis (async not possible in sync context — skip if not cached)
        # Use ``is_enabled_async`` for Redis-backed checks.

        # 3. Environment variable
        env_key = f"FF_{flag_name.upper()}"
        env_val = os.environ.get(env_key)
        if env_val is not None:
            return _parse_bool(env_val)

        # 4. Default
        return _DEFAULTS.get(flag_name, False)

    async def is_enabled_async(self, flag_name: str) -> bool:
        """Async version with Redis lookup."""
        # 1. Local override
        if flag_name in self._overrides:
            return self._overrides[flag_name]

        # 2. Redis
        if self._redis is not None:
            try:
                val = await self._redis.get(f"ff:{flag_name}")
                if val is not None:
                    return _parse_bool(str(val))
            except Exception:
                pass  # Fall through to env/default

        # 3. Environment variable
        env_key = f"FF_{flag_name.upper()}"
        env_val = os.environ.get(env_key)
        if env_val is not None:
            return _parse_bool(env_val)

        # 4. Default
        return _DEFAULTS.get(flag_name, False)

    async def set_flag(self, flag_name: str, enabled: bool) -> None:
        """Set a flag in Redis (persists across instances)."""
        if self._redis is not None:
            await self._redis.set(f"ff:{flag_name}", "1" if enabled else "0")
            logger.info("Feature flag %s set to %s (Redis)", flag_name, enabled)
        else:
            self._overrides[flag_name] = enabled
            logger.info("Feature flag %s set to %s (local)", flag_name, enabled)

    def override(self, flag_name: str, enabled: bool) -> None:
        """Set a local override (for testing). Not persisted."""
        self._overrides[flag_name] = enabled

    def clear_overrides(self) -> None:
        """Clear all local overrides."""
        self._overrides.clear()

    def all_flags(self) -> dict[str, bool]:
        """Return all known flags with their resolved values."""
        result = {}
        for name in _DEFAULTS:
            result[name] = self.is_enabled(name)
        return result


# Module-level singleton
flags = FeatureFlags()

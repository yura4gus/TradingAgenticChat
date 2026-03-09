"""PostgreSQL persistence layer for profiles, credits, and chat history.

Activated when ``DATABASE_URL`` environment variable is set.
Uses ``asyncpg`` for async connection pooling.

Tables (auto-created on first connect):
    chat_profiles  — user profiles (JSON)
    chat_credits   — credit balance and tier (denormalized for fast lookups)
    chat_history   — session logs (for analytics, not restored in UI)

When PostgreSQL is unavailable, the system falls back to Redis-only or
in-memory storage — profiles are still functional, just not persisted
across full restarts.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from logging_config import get_logger
from models.user_profile import UserProfile

logger = get_logger(__name__)

# SQL for auto-creating tables on first connect
_CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS chat_profiles (
    user_id       TEXT PRIMARY KEY,
    profile_json  JSONB NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS chat_credits (
    user_id            TEXT PRIMARY KEY REFERENCES chat_profiles(user_id),
    credits_balance    INTEGER NOT NULL DEFAULT 1000,
    subscription_tier  TEXT NOT NULL DEFAULT 'free',
    deposit_amount_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    last_reset_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS chat_history (
    id          BIGSERIAL PRIMARY KEY,
    session_id  TEXT NOT NULL,
    user_id     TEXT NOT NULL,
    asset       TEXT NOT NULL DEFAULT '',
    role        TEXT NOT NULL,
    content     TEXT NOT NULL DEFAULT '',
    metadata    JSONB DEFAULT '{}',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_history_user
    ON chat_history (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_chat_history_session
    ON chat_history (session_id, created_at);

CREATE TABLE IF NOT EXISTS chat_credit_ledger (
    id               BIGSERIAL PRIMARY KEY,
    user_id          TEXT NOT NULL,
    event_type       TEXT NOT NULL,
    task_type        TEXT NOT NULL,
    source           TEXT NOT NULL,
    request_id       TEXT NOT NULL DEFAULT '',
    idempotency_key  TEXT NOT NULL DEFAULT '',
    command          TEXT NOT NULL DEFAULT '',
    amount           INTEGER NOT NULL DEFAULT 0,
    balance_before   INTEGER NOT NULL DEFAULT 0,
    balance_after    INTEGER NOT NULL DEFAULT 0,
    metadata         JSONB NOT NULL DEFAULT '{}',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_credit_ledger_user_created
    ON chat_credit_ledger (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_credit_ledger_idempotency
    ON chat_credit_ledger (user_id, idempotency_key);
"""


class Database:
    """Async PostgreSQL client for persistent profile and credit storage."""

    def __init__(self, database_url: str) -> None:
        self._url = database_url
        self._pool = None

    async def connect(self) -> None:
        """Create connection pool and ensure tables exist."""
        try:
            import asyncpg
        except ImportError as exc:
            raise ImportError(
                "asyncpg package is required for PostgreSQL persistence. "
                "Install with: pip install asyncpg>=0.29"
            ) from exc

        self._pool = await asyncpg.create_pool(
            self._url,
            min_size=2,
            max_size=10,
            command_timeout=10,
        )
        async with self._pool.acquire() as conn:
            await conn.execute(_CREATE_TABLES_SQL)
        logger.info("PostgreSQL connected, tables ensured")

    async def close(self) -> None:
        """Close the connection pool."""
        if self._pool:
            await self._pool.close()
            logger.info("PostgreSQL connection pool closed")

    # -- profiles ----------------------------------------------------------

    async def load_profile(self, user_id: str) -> UserProfile | None:
        """Load a user profile from PostgreSQL."""
        if not self._pool:
            return None
        row = await self._pool.fetchrow(
            "SELECT profile_json FROM chat_profiles WHERE user_id = $1",
            user_id,
        )
        if row is None:
            return None
        try:
            data = row["profile_json"]
            if isinstance(data, str):
                data = json.loads(data)
            return UserProfile.model_validate(data)
        except Exception:
            logger.warning("Failed to parse profile from DB for %s", user_id)
            return None

    async def save_profile(self, user_id: str, profile: UserProfile) -> None:
        """Upsert a user profile into PostgreSQL."""
        if not self._pool:
            return
        profile_json = profile.model_dump_json()
        now = datetime.now(timezone.utc)
        await self._pool.execute(
            """
            INSERT INTO chat_profiles (user_id, profile_json, created_at, updated_at)
            VALUES ($1, $2::jsonb, $3, $3)
            ON CONFLICT (user_id) DO UPDATE
            SET profile_json = EXCLUDED.profile_json,
                updated_at = EXCLUDED.updated_at
            """,
            user_id,
            profile_json,
            now,
        )

    # -- credits -----------------------------------------------------------

    async def load_credits(self, user_id: str) -> dict | None:
        """Load credit state from PostgreSQL."""
        if not self._pool:
            return None
        row = await self._pool.fetchrow(
            """
            SELECT credits_balance, subscription_tier, deposit_amount_usd, last_reset_at
            FROM chat_credits WHERE user_id = $1
            """,
            user_id,
        )
        if row is None:
            return None
        return dict(row)

    async def save_credits(
        self,
        user_id: str,
        credits_balance: int,
        subscription_tier: str,
        deposit_amount_usd: float,
    ) -> None:
        """Upsert credit state into PostgreSQL."""
        if not self._pool:
            return
        now = datetime.now(timezone.utc)
        await self._pool.execute(
            """
            INSERT INTO chat_credits (user_id, credits_balance, subscription_tier,
                                      deposit_amount_usd, updated_at)
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (user_id) DO UPDATE
            SET credits_balance = EXCLUDED.credits_balance,
                subscription_tier = EXCLUDED.subscription_tier,
                deposit_amount_usd = EXCLUDED.deposit_amount_usd,
                updated_at = EXCLUDED.updated_at
            """,
            user_id,
            credits_balance,
            subscription_tier,
            deposit_amount_usd,
            now,
        )

    # -- chat history ------------------------------------------------------

    async def append_message(
        self,
        session_id: str,
        user_id: str,
        asset: str,
        role: str,
        content: str,
        metadata: dict | None = None,
    ) -> None:
        """Append a chat message to the history log."""
        if not self._pool:
            return
        await self._pool.execute(
            """
            INSERT INTO chat_history (session_id, user_id, asset, role, content, metadata)
            VALUES ($1, $2, $3, $4, $5, $6::jsonb)
            """,
            session_id,
            user_id,
            asset,
            role,
            content,
            json.dumps(metadata or {}),
        )

    async def get_session_history(
        self, session_id: str, limit: int = 100
    ) -> list[dict]:
        """Retrieve chat history for a session."""
        if not self._pool:
            return []
        rows = await self._pool.fetch(
            """
            SELECT role, content, metadata, created_at
            FROM chat_history
            WHERE session_id = $1
            ORDER BY created_at
            LIMIT $2
            """,
            session_id,
            limit,
        )
        return [dict(r) for r in rows]

    # -- credit ledger ------------------------------------------------------

    async def append_credit_ledger(
        self,
        *,
        user_id: str,
        event_type: str,
        task_type: str,
        source: str,
        request_id: str,
        idempotency_key: str,
        command: str,
        amount: int,
        balance_before: int,
        balance_after: int,
        metadata: dict | None = None,
    ) -> None:
        """Append immutable billing ledger entry."""
        if not self._pool:
            return
        await self._pool.execute(
            """
            INSERT INTO chat_credit_ledger (
                user_id, event_type, task_type, source,
                request_id, idempotency_key, command,
                amount, balance_before, balance_after, metadata
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb)
            """,
            user_id,
            event_type,
            task_type,
            source,
            request_id,
            idempotency_key,
            command,
            amount,
            balance_before,
            balance_after,
            json.dumps(metadata or {}),
        )


# ---------------------------------------------------------------------------
# Module-level singleton (None if DATABASE_URL not set)
# ---------------------------------------------------------------------------

_db: Database | None = None


async def get_database() -> Database | None:
    """Get or create the database singleton.

    Returns ``None`` if ``DATABASE_URL`` is not set — the system
    continues to function without PostgreSQL (profiles stored in
    Redis or memory only).
    """
    global _db
    if _db is not None:
        return _db

    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        logger.info("DATABASE_URL not set — PostgreSQL persistence disabled")
        return None

    _db = Database(database_url)
    try:
        await _db.connect()
    except Exception:
        logger.exception("Failed to connect to PostgreSQL — persistence disabled")
        _db = None
        return None
    return _db


async def close_database() -> None:
    """Close the database connection pool (called on shutdown)."""
    global _db
    if _db:
        await _db.close()
        _db = None

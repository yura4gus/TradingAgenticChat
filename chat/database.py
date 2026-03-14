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
import uuid
from datetime import datetime, timezone
from typing import Any

from chat.identity_bootstrap import (
    derive_username_candidates,
    extract_linked_accounts,
    normalize_username,
    username_with_suffix,
)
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

    # -- v2 identity bootstrap ---------------------------------------------

    async def bootstrap_user_identity(
        self,
        *,
        external_id: str,
        claims: dict[str, Any],
    ) -> dict[str, str] | None:
        """Create or resolve user/workspace identity in v2 schema.

        Returns a mapping with ``user_id`` and ``workspace_id`` when successful.
        Returns ``None`` if DB is unavailable or v2 tables are not present.
        """
        if not self._pool:
            return None

        ext = (external_id or "").strip()
        if not ext:
            return None

        try:
            async with self._pool.acquire() as conn:
                async with conn.transaction():
                    user_row = await conn.fetchrow(
                        "SELECT id, username, display_name FROM users WHERE external_id = $1",
                        ext,
                    )

                    if user_row is None:
                        user_id = await self._insert_user_with_unique_username(conn, ext, claims)
                        user_row = await conn.fetchrow(
                            "SELECT id, username, display_name FROM users WHERE id = $1",
                            user_id,
                        )
                    else:
                        await conn.execute(
                            """
                            UPDATE users
                            SET email = COALESCE($2, email),
                                display_name = COALESCE($3, display_name),
                                avatar_url = COALESCE($4, avatar_url),
                                updated_at = now()
                            WHERE external_id = $1
                            """,
                            ext,
                            _coerce_text(claims.get("email")),
                            _claims_display_name(claims),
                            _coerce_text(claims.get("picture") or claims.get("avatar_url")),
                        )

                    if user_row is None:
                        return None

                    user_id = user_row["id"]
                    username = _coerce_text(user_row["username"]) or "user"
                    display_name = _coerce_text(user_row["display_name"]) or "User"

                    workspace_row = await conn.fetchrow(
                        "SELECT id FROM workspaces WHERE owner_id = $1 ORDER BY created_at LIMIT 1",
                        user_id,
                    )
                    if workspace_row is None:
                        workspace_id = await self._insert_personal_workspace(
                            conn,
                            owner_id=user_id,
                            username=username,
                            display_name=display_name,
                        )
                    else:
                        workspace_id = workspace_row["id"]

                    await conn.execute(
                        """
                        INSERT INTO workspace_members (workspace_id, user_id, role, permissions)
                        VALUES ($1, $2, 'owner', '{}'::jsonb)
                        ON CONFLICT (workspace_id, user_id)
                        DO UPDATE SET role = 'owner', updated_at = now()
                        """,
                        workspace_id,
                        user_id,
                    )

                    await self._upsert_linked_accounts(conn, user_id=user_id, claims=claims)

                    return {
                        "user_id": str(user_id),
                        "workspace_id": str(workspace_id),
                    }
        except Exception:
            logger.exception("Identity bootstrap failed")
            return None

    async def _insert_user_with_unique_username(
        self,
        conn: Any,
        external_id: str,
        claims: dict[str, Any],
    ) -> Any:
        display_name = _claims_display_name(claims) or "User"
        email = _coerce_text(claims.get("email"))
        avatar = _coerce_text(claims.get("picture") or claims.get("avatar_url"))
        metadata = {
            "auth_provider": _coerce_text(claims.get("iss") or claims.get("provider")) or "auth",
            "sub": external_id,
        }
        base_candidates = derive_username_candidates(claims, external_id)
        for base in base_candidates:
            for attempt in range(0, 20):
                candidate = username_with_suffix(base, attempt)
                try:
                    row = await conn.fetchrow(
                        """
                        INSERT INTO users (
                            external_id, username, email,
                            display_name, avatar_url, metadata
                        )
                        VALUES ($1, $2, $3, $4, $5, $6::jsonb)
                        RETURNING id
                        """,
                        external_id,
                        candidate,
                        email,
                        display_name,
                        avatar,
                        json.dumps(metadata),
                    )
                    if row:
                        return row["id"]
                except Exception as exc:
                    message = str(exc).lower()
                    if "users_external_id_key" in message or "external_id" in message:
                        existing = await conn.fetchrow(
                            "SELECT id FROM users WHERE external_id = $1",
                            external_id,
                        )
                        if existing:
                            return existing["id"]
                    if "users_username_key" in message or "username" in message:
                        continue
                    raise
        raise RuntimeError("Unable to allocate unique username")

    async def _insert_personal_workspace(
        self,
        conn: Any,
        *,
        owner_id: Any,
        username: str,
        display_name: str,
    ) -> Any:
        base_slug = normalize_username(username, fallback=display_name)
        base_slug = f"ws_{base_slug}"[:48]
        workspace_name = f"{display_name} Workspace".strip()
        for attempt in range(0, 20):
            suffix = "" if attempt == 0 else f"_{attempt + 1}"
            slug = f"{base_slug[: 48 - len(suffix)]}{suffix}"
            try:
                row = await conn.fetchrow(
                    """
                    INSERT INTO workspaces (name, slug, owner_id, plan, settings, quotas, metadata)
                    VALUES ($1, $2, $3, 'free', '{}'::jsonb, '{}'::jsonb, '{}'::jsonb)
                    RETURNING id
                    """,
                    workspace_name,
                    slug,
                    owner_id,
                )
                if row:
                    return row["id"]
            except Exception as exc:
                if "workspaces_slug_key" in str(exc).lower() or "slug" in str(exc).lower():
                    continue
                raise
        raise RuntimeError("Unable to allocate workspace slug")

    async def _upsert_linked_accounts(
        self, conn: Any, *, user_id: Any, claims: dict[str, Any]
    ) -> None:
        for link in extract_linked_accounts(claims):
            provider = _coerce_text(link.get("provider"))
            provider_account_id = _coerce_text(link.get("provider_account_id"))
            if not provider or not provider_account_id:
                continue

            existing_owner = await conn.fetchrow(
                """
                SELECT user_id
                FROM user_linked_accounts
                WHERE provider = $1 AND provider_account_id = $2
                """,
                provider,
                provider_account_id,
            )
            if existing_owner and str(existing_owner["user_id"]) != str(user_id):
                logger.warning(
                    "Linked account already belongs to another user",
                    extra={"provider": provider, "provider_account_id": provider_account_id},
                )
                continue

            await conn.execute(
                """
                INSERT INTO user_linked_accounts (
                    user_id, provider, provider_account_id,
                    username, display_name, metadata
                )
                VALUES ($1, $2, $3, $4, $5, '{}'::jsonb)
                ON CONFLICT (user_id, provider)
                DO UPDATE SET
                    provider_account_id = EXCLUDED.provider_account_id,
                    username = COALESCE(EXCLUDED.username, user_linked_accounts.username),
                    display_name = COALESCE(
                        EXCLUDED.display_name,
                        user_linked_accounts.display_name
                    ),
                    updated_at = now()
                """,
                user_id,
                provider,
                provider_account_id,
                _coerce_text(link.get("username")),
                _coerce_text(link.get("display_name")),
            )

    async def ensure_v2_conversation(
        self,
        *,
        workspace_id: str,
        user_id: str,
        asset_symbol: str,
        chat_id: str,
    ) -> str | None:
        """Resolve/create a v2 conversation for the current chat context."""
        if not self._pool:
            return None
        ws_uuid = _to_uuid_or_none(workspace_id)
        user_uuid = _to_uuid_or_none(user_id)
        if ws_uuid is None or user_uuid is None:
            return None
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    SELECT id
                    FROM conversations
                    WHERE workspace_id = $1
                      AND deleted_at IS NULL
                      AND metadata->>'chat_id' = $2
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    ws_uuid,
                    chat_id,
                )
                if row:
                    return str(row["id"])

                metadata = {
                    "chat_id": chat_id,
                    "asset_symbol": (asset_symbol or "").upper(),
                }
                title = f"{(asset_symbol or 'Market').upper()} chat"
                created = await conn.fetchrow(
                    """
                    INSERT INTO conversations (
                        workspace_id, created_by, type, status,
                        title, metadata, last_message_at
                    )
                    VALUES ($1, $2, 'agent_chat', 'active', $3, $4::jsonb, now())
                    RETURNING id
                    """,
                    ws_uuid,
                    user_uuid,
                    title,
                    json.dumps(metadata),
                )
                if created is None:
                    return None

                conv_id = created["id"]
                await conn.execute(
                    """
                    INSERT INTO chat_participants (conversation_id, participant_type, user_id, role)
                    VALUES ($1, 'user', $2, 'owner')
                    ON CONFLICT DO NOTHING
                    """,
                    conv_id,
                    user_uuid,
                )
                return str(conv_id)
        except Exception:
            logger.exception("Failed to ensure v2 conversation")
            return None

    async def append_v2_message(
        self,
        *,
        conversation_id: str,
        role: str,
        content: str,
        sender_user_id: str | None = None,
        sender_agent_id: str | None = None,
        request_id: str | None = None,
        status: str = "visible",
        stream_status: str = "complete",
        error_text: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str | None:
        """Persist one message (+text part when content exists) to v2 tables."""
        if not self._pool:
            return None
        conv_uuid = _to_uuid_or_none(conversation_id)
        if conv_uuid is None:
            return None

        request_uuid = _stable_request_uuid(request_id) if request_id else None
        sender_user_uuid = _to_uuid_or_none(sender_user_id)
        sender_agent_uuid = _to_uuid_or_none(sender_agent_id)
        preview = (content or "").strip()[:500]
        safe_status = status if status in {"visible", "deleted", "redacted"} else "visible"
        safe_stream = (
            stream_status
            if stream_status
            in {"created", "streaming", "complete", "error", "cancelled", "partial"}
            else "complete"
        )
        safe_role = (
            role
            if role in {"user", "assistant", "system", "tool", "agent", "human_participant"}
            else "assistant"
        )

        if safe_role in {"user", "human_participant"}:
            sender_agent_uuid = None
            if sender_user_uuid is None:
                return None
        elif safe_role in {"assistant", "tool", "agent"}:
            sender_user_uuid = None
            sender_agent_uuid = None
        else:
            sender_user_uuid = None
            sender_agent_uuid = None

        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    INSERT INTO messages (
                        conversation_id, request_id, role,
                        sender_user_id, sender_agent_id,
                        status, stream_status, error_text,
                        text_preview, metadata
                    )
                    VALUES (
                        $1, $2, $3::message_role, $4, $5,
                        $6, $7, $8,
                        $9, $10::jsonb
                    )
                    RETURNING id
                    """,
                    conv_uuid,
                    request_uuid,
                    safe_role,
                    sender_user_uuid,
                    sender_agent_uuid,
                    safe_status,
                    safe_stream,
                    error_text,
                    preview,
                    json.dumps(metadata or {}),
                )
                if row is None:
                    return None
                msg_id = row["id"]

                if content:
                    await conn.execute(
                        """
                        INSERT INTO message_parts (
                            message_id, conversation_id, ordinal, type, body, payload
                        )
                        VALUES ($1, $2, 1, 'text', $3, '{}'::jsonb)
                        """,
                        msg_id,
                        conv_uuid,
                        content,
                    )

                await conn.execute(
                    """
                    UPDATE conversations
                    SET last_message_at = now(),
                        message_count = message_count + 1,
                        updated_at = now()
                    WHERE id = $1
                    """,
                    conv_uuid,
                )
                return str(msg_id)
        except Exception:
            logger.exception("Failed to append v2 message")
            return None

    async def append_v2_message_chunk(self, *, message_id: str, chunk: str) -> bool:
        if not self._pool:
            return False
        msg_uuid = _to_uuid_or_none(message_id)
        if msg_uuid is None:
            return False
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT conversation_id FROM messages WHERE id = $1",
                    msg_uuid,
                )
                if row is None:
                    return False
                conv_uuid = row["conversation_id"]
                await conn.execute(
                    """
                    UPDATE messages
                    SET stream_status = 'streaming',
                        updated_at = now(),
                        text_preview = LEFT(COALESCE(text_preview, '') || $2, 500)
                    WHERE id = $1
                    """,
                    msg_uuid,
                    chunk,
                )
                updated = await conn.execute(
                    """
                    UPDATE message_parts
                    SET body = COALESCE(body, '') || $2
                    WHERE message_id = $1 AND ordinal = 1
                    """,
                    msg_uuid,
                    chunk,
                )
                if str(updated).endswith("0"):
                    await conn.execute(
                        """
                        INSERT INTO message_parts (
                            message_id, conversation_id, ordinal, type, body, payload
                        )
                        VALUES ($1, $2, 1, 'text', $3, '{}'::jsonb)
                        """,
                        msg_uuid,
                        conv_uuid,
                        chunk,
                    )
            return True
        except Exception:
            logger.exception("Failed to append v2 message chunk")
            return False

    async def finalize_v2_message(
        self,
        *,
        message_id: str,
        stream_status: str,
        error_text: str | None = None,
    ) -> bool:
        if not self._pool:
            return False
        msg_uuid = _to_uuid_or_none(message_id)
        if msg_uuid is None:
            return False
        safe_stream = (
            stream_status
            if stream_status
            in {"created", "streaming", "complete", "error", "cancelled", "partial"}
            else "complete"
        )
        try:
            async with self._pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE messages
                    SET stream_status = $2,
                        error_text = $3,
                        updated_at = now()
                    WHERE id = $1
                    """,
                    msg_uuid,
                    safe_stream,
                    _coerce_text(error_text),
                )
            return True
        except Exception:
            logger.exception("Failed to finalize v2 message")
            return False

    async def list_v2_messages(
        self,
        *,
        conversation_id: str,
        workspace_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        if not self._pool:
            return []
        conv_uuid = _to_uuid_or_none(conversation_id)
        if conv_uuid is None:
            return []
        ws_uuid = _to_uuid_or_none(workspace_id) if workspace_id else None
        try:
            async with self._pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT m.id, m.request_id, m.role, m.status, m.stream_status,
                           m.error_text, m.text_preview, m.metadata, m.created_at,
                           COALESCE(
                             jsonb_agg(
                               jsonb_build_object(
                                 'id', mp.id,
                                 'ordinal', mp.ordinal,
                                 'type', mp.type,
                                 'body', mp.body,
                                 'payload', mp.payload,
                                 'created_at', mp.created_at
                               ) ORDER BY mp.ordinal
                             ) FILTER (WHERE mp.id IS NOT NULL),
                             '[]'::jsonb
                           ) AS parts
                    FROM messages m
                    LEFT JOIN message_parts mp ON mp.message_id = m.id
                    JOIN conversations c ON c.id = m.conversation_id
                    WHERE m.conversation_id = $1
                      AND ($3::uuid IS NULL OR c.workspace_id = $3)
                    GROUP BY m.id
                    ORDER BY m.created_at ASC
                    LIMIT $2
                    """,
                    conv_uuid,
                    limit,
                    ws_uuid,
                )
                return [dict(r) for r in rows]
        except Exception:
            logger.exception("Failed to list v2 messages")
            return []

    async def list_v2_messages_paginated(
        self,
        *,
        conversation_id: str,
        workspace_id: str,
        cursor_created_at: str | None = None,
        cursor_message_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        if not self._pool:
            return []
        conv_uuid = _to_uuid_or_none(conversation_id)
        ws_uuid = _to_uuid_or_none(workspace_id)
        if conv_uuid is None or ws_uuid is None:
            return []
        msg_cursor_uuid = _to_uuid_or_none(cursor_message_id)
        try:
            async with self._pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT m.id, m.request_id, m.role, m.status, m.stream_status,
                           m.error_text, m.text_preview, m.metadata, m.created_at,
                           COALESCE(
                             jsonb_agg(
                               jsonb_build_object(
                                 'id', mp.id,
                                 'ordinal', mp.ordinal,
                                 'type', mp.type,
                                 'body', mp.body,
                                 'payload', mp.payload,
                                 'created_at', mp.created_at
                               ) ORDER BY mp.ordinal
                             ) FILTER (WHERE mp.id IS NOT NULL),
                             '[]'::jsonb
                           ) AS parts
                    FROM messages m
                    LEFT JOIN message_parts mp ON mp.message_id = m.id
                    JOIN conversations c ON c.id = m.conversation_id
                    WHERE m.conversation_id = $1
                      AND c.workspace_id = $2
                      AND (
                        $3::timestamptz IS NULL
                        OR m.created_at > $3::timestamptz
                        OR (
                          m.created_at = $3::timestamptz
                          AND ($4::uuid IS NULL OR m.id > $4::uuid)
                        )
                      )
                    GROUP BY m.id
                    ORDER BY m.created_at ASC, m.id ASC
                    LIMIT $5
                    """,
                    conv_uuid,
                    ws_uuid,
                    cursor_created_at,
                    msg_cursor_uuid,
                    max(1, min(200, int(limit))),
                )
                return [dict(r) for r in rows]
        except Exception:
            logger.exception("Failed to list paginated v2 messages")
            return []

    async def list_v2_messages_recent(
        self,
        *,
        conversation_id: str,
        workspace_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Return the latest N messages in chronological order."""
        if not self._pool:
            return []
        conv_uuid = _to_uuid_or_none(conversation_id)
        if conv_uuid is None:
            return []
        ws_uuid = _to_uuid_or_none(workspace_id) if workspace_id else None
        try:
            async with self._pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    WITH recent AS (
                        SELECT m.id, m.request_id, m.role, m.status, m.stream_status,
                               m.error_text, m.text_preview, m.metadata, m.created_at
                        FROM messages m
                        JOIN conversations c ON c.id = m.conversation_id
                        WHERE m.conversation_id = $1
                          AND ($3::uuid IS NULL OR c.workspace_id = $3)
                        ORDER BY m.created_at DESC, m.id DESC
                        LIMIT $2
                    )
                    SELECT r.id, r.request_id, r.role, r.status, r.stream_status,
                           r.error_text, r.text_preview, r.metadata, r.created_at,
                           COALESCE(
                             jsonb_agg(
                               jsonb_build_object(
                                 'id', mp.id,
                                 'ordinal', mp.ordinal,
                                 'type', mp.type,
                                 'body', mp.body,
                                 'payload', mp.payload,
                                 'created_at', mp.created_at
                               ) ORDER BY mp.ordinal
                             ) FILTER (WHERE mp.id IS NOT NULL),
                             '[]'::jsonb
                           ) AS parts
                    FROM recent r
                    LEFT JOIN message_parts mp ON mp.message_id = r.id
                    GROUP BY r.id, r.request_id, r.role, r.status, r.stream_status,
                             r.error_text, r.text_preview, r.metadata, r.created_at
                    ORDER BY r.created_at ASC, r.id ASC
                    """,
                    conv_uuid,
                    max(1, min(500, int(limit))),
                    ws_uuid,
                )
                return [dict(r) for r in rows]
        except Exception:
            logger.exception("Failed to list recent v2 messages")
            return []

    async def list_v2_request_records(
        self,
        *,
        conversation_id: str,
        workspace_id: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Return latest request_records payloads in chronological order."""
        if not self._pool:
            return []
        conv_uuid = _to_uuid_or_none(conversation_id)
        ws_uuid = _to_uuid_or_none(workspace_id)
        if conv_uuid is None or ws_uuid is None:
            return []
        try:
            async with self._pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT * FROM (
                        SELECT request_id, payload, idempotency_key, created_at
                        FROM request_records
                        WHERE conversation_id = $1
                          AND workspace_id = $2
                        ORDER BY created_at DESC, id DESC
                        LIMIT $3
                    ) t
                    ORDER BY created_at ASC
                    """,
                    conv_uuid,
                    ws_uuid,
                    max(1, min(500, int(limit))),
                )
                return [dict(r) for r in rows]
        except Exception:
            logger.exception("Failed to list v2 request records")
            return []

    async def list_v2_threads(
        self,
        *,
        workspace_id: str,
        user_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        if not self._pool:
            return []
        ws_uuid = _to_uuid_or_none(workspace_id)
        user_uuid = _to_uuid_or_none(user_id) if user_id else None
        if ws_uuid is None:
            return []
        try:
            async with self._pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT c.id, c.title, c.status, c.last_message_at, c.message_count,
                           c.created_at, c.updated_at,
                           c.metadata->>'chat_id' AS chat_id,
                           c.metadata->>'asset_symbol' AS asset_symbol
                    FROM conversations c
                    WHERE c.workspace_id = $1
                      AND c.deleted_at IS NULL
                      AND ($3::uuid IS NULL OR c.created_by = $3)
                    ORDER BY c.last_message_at DESC NULLS LAST, c.created_at DESC
                    LIMIT $2
                    """,
                    ws_uuid,
                    limit,
                    user_uuid,
                )
                return [dict(r) for r in rows]
        except Exception:
            logger.exception("Failed to list v2 threads")
            return []

    async def resolve_v2_chat(
        self,
        *,
        workspace_id: str,
        chat_id: str,
    ) -> dict[str, Any] | None:
        if not self._pool:
            return None
        ws_uuid = _to_uuid_or_none(workspace_id)
        if ws_uuid is None or not chat_id:
            return None
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    SELECT c.id, c.title, c.status,
                           c.metadata->>'chat_id' AS chat_id,
                           c.metadata->>'asset_symbol' AS asset_symbol
                    FROM conversations c
                    WHERE c.workspace_id = $1
                      AND c.deleted_at IS NULL
                      AND c.metadata->>'chat_id' = $2
                    ORDER BY c.created_at DESC
                    LIMIT 1
                    """,
                    ws_uuid,
                    chat_id,
                )
                return dict(row) if row else None
        except Exception:
            logger.exception("Failed to resolve v2 chat")
            return None

    async def append_v2_llm_transaction(
        self,
        *,
        workspace_id: str,
        user_id: str,
        request_id: str,
        conversation_id: str,
        model: str,
        provider: str,
        tokens_in: int,
        tokens_out: int,
        latency_ms: int,
        cost_usd: float,
        status: str = "completed",
    ) -> bool:
        if not self._pool:
            return False
        ws_uuid = _to_uuid_or_none(workspace_id)
        user_uuid = _to_uuid_or_none(user_id)
        conv_uuid = _to_uuid_or_none(conversation_id)
        req_uuid = _stable_request_uuid(request_id)
        if ws_uuid is None or user_uuid is None or conv_uuid is None:
            return False
        try:
            async with self._pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO llm_transactions (
                        workspace_id, user_id, request_id, conversation_id,
                        model, provider, status, tokens_in, tokens_out,
                        latency_ms, cost_usd, created_at
                    )
                    VALUES (
                        $1, $2, $3, $4,
                        $5, $6, $7, $8, $9,
                        $10, $11, now()
                    )
                    """,
                    ws_uuid,
                    user_uuid,
                    req_uuid,
                    conv_uuid,
                    model,
                    provider,
                    status,
                    int(tokens_in),
                    int(tokens_out),
                    int(latency_ms),
                    float(cost_usd),
                )
            return True
        except Exception:
            return False

    async def upsert_v2_request_state(
        self,
        *,
        request_id: str,
        conversation_id: str,
        workspace_id: str,
        user_id: str,
        request_kind: str,
        status: str,
        stage: str,
        progress: int,
        asset_symbol: str,
    ) -> str | None:
        """Persist request-level state transitions in v2 request tables."""
        if not self._pool:
            return None
        req_uuid = _stable_request_uuid(request_id)
        conv_uuid = _to_uuid_or_none(conversation_id)
        ws_uuid = _to_uuid_or_none(workspace_id)
        user_uuid = _to_uuid_or_none(user_id)
        if conv_uuid is None or ws_uuid is None or user_uuid is None:
            return None

        status_map = {
            "in_progress": "running",
            "done": "completed",
            "stopped": "cancelled",
        }
        normalized_status = status_map.get(status, status)
        safe_status = (
            normalized_status
            if normalized_status
            in {
                "pending",
                "running",
                "streaming",
                "awaiting_tool",
                "awaiting_approval",
                "completed",
                "failed",
                "cancelled",
                "timeout",
            }
            else "running"
        )

        try:
            async with self._pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO requests (
                        id, conversation_id, workspace_id, user_id,
                        kind, status, input_summary, context_refs,
                        started_at, created_at, updated_at
                    )
                    VALUES (
                        $1, $2, $3, $4,
                        $5, $6::request_status, $7, $8::jsonb,
                        CASE
                            WHEN $6::request_status IN ('running', 'streaming') THEN now()
                            ELSE NULL
                        END,
                        now(), now()
                    )
                    ON CONFLICT (id) DO UPDATE
                    SET status = EXCLUDED.status,
                        kind = COALESCE(NULLIF(EXCLUDED.kind, ''), requests.kind),
                        updated_at = now(),
                        started_at = COALESCE(requests.started_at, EXCLUDED.started_at),
                        completed_at = CASE
                            WHEN EXCLUDED.status IN (
                                'completed', 'failed', 'cancelled', 'timeout'
                            ) THEN now()
                            ELSE requests.completed_at
                        END
                    """,
                    req_uuid,
                    conv_uuid,
                    ws_uuid,
                    user_uuid,
                    (request_kind or "request"),
                    safe_status,
                    stage or None,
                    json.dumps(
                        {"asset_symbol": (asset_symbol or "").upper(), "progress": int(progress)}
                    ),
                )

                next_ordinal_row = await conn.fetchrow(
                    """
                    SELECT COALESCE(MAX(ordinal), 0) + 1 AS next_ordinal
                    FROM request_steps
                    WHERE request_id = $1
                    """,
                    req_uuid,
                )
                next_ordinal = int(next_ordinal_row["next_ordinal"]) if next_ordinal_row else 1
                safe_step_status = {
                    "in_progress": "running",
                    "done": "completed",
                    "stopped": "cancelled",
                    "failed": "failed",
                }.get(status, "running")
                safe_step_status = (
                    safe_step_status
                    if safe_step_status
                    in {"pending", "running", "completed", "failed", "skipped", "timeout"}
                    else "running"
                )

                await conn.execute(
                    """
                    INSERT INTO request_steps (
                        request_id, conversation_id, ordinal,
                        type, status, stage, label,
                        metadata, created_at
                    )
                    VALUES (
                        $1, $2, $3,
                        'aggregation', $4::request_step_status, $5, $6,
                        $7::jsonb, now()
                    )
                    """,
                    req_uuid,
                    conv_uuid,
                    next_ordinal,
                    safe_step_status,
                    stage or None,
                    stage or request_kind or "request",
                    json.dumps({"progress": int(progress)}),
                )
                return str(req_uuid)
        except Exception:
            logger.exception("Failed to upsert v2 request state")
            return None

    async def append_v2_request_record(
        self,
        *,
        request_id: str,
        conversation_id: str,
        workspace_id: str,
        payload: dict[str, Any],
    ) -> bool:
        """Persist final request record payload in v2 table."""
        if not self._pool:
            return False
        req_uuid = _stable_request_uuid(request_id)
        conv_uuid = _to_uuid_or_none(conversation_id)
        ws_uuid = _to_uuid_or_none(workspace_id)
        if conv_uuid is None or ws_uuid is None:
            return False

        try:
            async with self._pool.acquire() as conn:
                next_ordinal_row = await conn.fetchrow(
                    """
                    SELECT COALESCE(MAX(ordinal), 0) + 1 AS next_ordinal
                    FROM request_records
                    WHERE request_id = $1
                    """,
                    req_uuid,
                )
                next_ordinal = int(next_ordinal_row["next_ordinal"]) if next_ordinal_row else 1
                idem = _coerce_text(payload.get("idempotencyKey")) or f"{request_id}:record"
                body = _coerce_text(payload.get("completionSummary")) or _coerce_text(
                    payload.get("finalOutcome")
                )

                await conn.execute(
                    """
                    INSERT INTO request_records (
                        request_id, workspace_id, conversation_id,
                        ordinal, record_type, body, payload,
                        idempotency_key, metadata
                    )
                    VALUES ($1, $2, $3, $4, 'request_record', $5, $6::jsonb, $7, '{}'::jsonb)
                    ON CONFLICT DO NOTHING
                    """,
                    req_uuid,
                    ws_uuid,
                    conv_uuid,
                    next_ordinal,
                    body,
                    json.dumps(payload),
                    idem,
                )

                await conn.execute(
                    """
                    UPDATE requests
                    SET status = 'completed', completed_at = now(), updated_at = now()
                    WHERE id = $1
                    """,
                    req_uuid,
                )
            return True
        except Exception:
            logger.exception("Failed to append v2 request record")
            return False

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

    async def get_session_history(self, session_id: str, limit: int = 100) -> list[dict]:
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


def _coerce_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _claims_display_name(claims: dict[str, Any]) -> str | None:
    for key in ("name", "display_name", "preferred_username", "nickname"):
        text = _coerce_text(claims.get(key))
        if text:
            return text
    return None


def _to_uuid_or_none(value: str | None) -> uuid.UUID | None:
    text = _coerce_text(value)
    if not text:
        return None
    try:
        return uuid.UUID(text)
    except Exception:
        return None


def _stable_request_uuid(request_id: str | None) -> uuid.UUID:
    text = _coerce_text(request_id) or "request"
    try:
        return uuid.UUID(text)
    except Exception:
        return uuid.uuid5(uuid.NAMESPACE_URL, f"ratexai:request:{text}")

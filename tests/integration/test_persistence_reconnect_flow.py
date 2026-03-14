from __future__ import annotations

import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import httpx
import pytest

if sys.version_info < (3, 11):
    pytest.skip(
        "persistence reconnect integration tests require Python 3.11+", allow_module_level=True
    )

import app as app_module


@dataclass
class _Conversation:
    id: str
    workspace_id: str
    created_by: str
    chat_id: str
    asset_symbol: str
    title: str
    status: str = "active"


class _FakePersistenceDB:
    def __init__(self) -> None:
        self.identities: dict[str, dict[str, str]] = {}
        self.conversations: dict[str, _Conversation] = {}
        self.by_ws_chat: dict[tuple[str, str], str] = {}
        self.messages: dict[str, dict] = {}
        self.parts: dict[str, list[dict]] = {}

    async def bootstrap_user_identity(self, *, external_id: str, claims: dict):
        if external_id not in self.identities:
            self.identities[external_id] = {
                "user_id": str(uuid.uuid4()),
                "workspace_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"ws:{external_id}")),
            }
        return self.identities[external_id]

    async def ensure_v2_conversation(
        self,
        *,
        workspace_id: str,
        user_id: str,
        asset_symbol: str,
        chat_id: str,
    ) -> str | None:
        key = (workspace_id, chat_id)
        existing = self.by_ws_chat.get(key)
        if existing:
            return existing
        conv_id = str(uuid.uuid4())
        conv = _Conversation(
            id=conv_id,
            workspace_id=workspace_id,
            created_by=user_id,
            chat_id=chat_id,
            asset_symbol=(asset_symbol or "").upper(),
            title=f"{(asset_symbol or 'Market').upper()} chat",
        )
        self.conversations[conv_id] = conv
        self.by_ws_chat[key] = conv_id
        return conv_id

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
        metadata: dict | None = None,
    ) -> str | None:
        if conversation_id not in self.conversations:
            return None
        msg_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        self.messages[msg_id] = {
            "id": msg_id,
            "conversation_id": conversation_id,
            "request_id": request_id,
            "role": role,
            "status": status,
            "stream_status": stream_status,
            "error_text": error_text,
            "text_preview": (content or "")[:500],
            "metadata": metadata or {},
            "created_at": created_at,
            "sender_user_id": sender_user_id,
            "sender_agent_id": sender_agent_id,
        }
        self.parts[msg_id] = []
        if content:
            self.parts[msg_id].append(
                {
                    "id": str(uuid.uuid4()),
                    "ordinal": 1,
                    "type": "text",
                    "body": content,
                    "payload": {},
                    "created_at": created_at,
                }
            )
        return msg_id

    async def append_v2_message_chunk(self, *, message_id: str, chunk: str) -> bool:
        if message_id not in self.messages:
            return False
        self.messages[message_id]["stream_status"] = "streaming"
        existing = self.parts.get(message_id, [])
        if existing:
            existing[0]["body"] = f"{existing[0].get('body', '')}{chunk}"
        else:
            existing.append(
                {
                    "id": str(uuid.uuid4()),
                    "ordinal": 1,
                    "type": "text",
                    "body": chunk,
                    "payload": {},
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            )
        self.parts[message_id] = existing
        return True

    async def finalize_v2_message(
        self, *, message_id: str, stream_status: str, error_text: str | None = None
    ) -> bool:
        if message_id not in self.messages:
            return False
        self.messages[message_id]["stream_status"] = stream_status
        self.messages[message_id]["error_text"] = error_text
        return True

    async def append_v2_llm_transaction(self, **kwargs):
        return True

    async def resolve_v2_chat(self, *, workspace_id: str, chat_id: str):
        conv_id = self.by_ws_chat.get((workspace_id, chat_id))
        if not conv_id:
            return None
        conv = self.conversations[conv_id]
        return {
            "id": conv.id,
            "title": conv.title,
            "status": conv.status,
            "chat_id": conv.chat_id,
            "asset_symbol": conv.asset_symbol,
        }

    async def list_v2_messages(
        self, *, conversation_id: str, workspace_id: str | None = None, limit: int = 200
    ):
        conv = self.conversations.get(conversation_id)
        if conv is None:
            return []
        if workspace_id and conv.workspace_id != workspace_id:
            return []
        rows = []
        for msg in self.messages.values():
            if msg["conversation_id"] != conversation_id:
                continue
            row = dict(msg)
            row["parts"] = self.parts.get(msg["id"], [])
            rows.append(row)
        rows.sort(key=lambda r: (r.get("created_at") or "", r.get("id") or ""))
        return rows[:limit]

    async def list_v2_messages_paginated(
        self,
        *,
        conversation_id: str,
        workspace_id: str,
        cursor_created_at: str | None = None,
        cursor_message_id: str | None = None,
        limit: int = 50,
    ):
        rows = await self.list_v2_messages(
            conversation_id=conversation_id,
            workspace_id=workspace_id,
            limit=10000,
        )
        if cursor_created_at:
            rows = [
                r
                for r in rows
                if (r.get("created_at"), r.get("id")) > (cursor_created_at, cursor_message_id or "")
            ]
        return rows[:limit]

    async def list_v2_threads(
        self, *, workspace_id: str, user_id: str | None = None, limit: int = 50
    ):
        rows = []
        for conv in self.conversations.values():
            if conv.workspace_id != workspace_id:
                continue
            if user_id and conv.created_by != user_id:
                continue
            rows.append(
                {
                    "id": conv.id,
                    "title": conv.title,
                    "status": conv.status,
                    "last_message_at": None,
                    "message_count": sum(
                        1 for m in self.messages.values() if m["conversation_id"] == conv.id
                    ),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                    "chat_id": conv.chat_id,
                    "asset_symbol": conv.asset_symbol,
                }
            )
        return rows[:limit]


@pytest.fixture(autouse=True)
def _reset_app_globals():
    app_module._client_session_map.clear()
    app_module._seen_message_ids.clear()
    yield
    app_module._client_session_map.clear()
    app_module._seen_message_ids.clear()


@pytest.fixture
async def http_client():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_module.app),
        base_url="http://test",
    ) as client:
        yield client


@pytest.mark.asyncio
async def test_reconnect_fetch_history_from_db(monkeypatch: pytest.MonkeyPatch, http_client):
    fake_db = _FakePersistenceDB()

    def _fake_require_auth(auth):
        token = (auth or {}).get("token", "")
        sub = token or "user-a"
        return {"sub": sub, "name": sub}

    async def _fake_route_command(_text, _profile, _asset, request_id):
        from chat.persistence_v2 import persist_assistant_message

        await persist_assistant_message(content="assistant-reply", request_id=request_id)

    monkeypatch.setattr(app_module, "require_auth", _fake_require_auth)
    monkeypatch.setattr(app_module, "get_database", AsyncMock(return_value=fake_db))
    monkeypatch.setattr(app_module, "route_command", _fake_route_command)

    import chat.persistence_v2 as p2

    monkeypatch.setattr(p2, "get_database", AsyncMock(return_value=fake_db))

    sid1 = "sid-user-a-1"
    await app_module.on_connect(
        sid1,
        {},
        {"token": "user-a", "chatProfile": "BTC", "sessionId": "client-a"},
    )
    await app_module.on_connection_successful(sid1)
    await app_module.on_client_message(sid1, {"message": {"content": "hello"}})

    conv = next(iter(fake_db.conversations.values()))
    conv_id = conv.id

    await app_module.on_disconnect(sid1)

    sid2 = "sid-user-a-2"
    await app_module.on_connect(
        sid2,
        {},
        {"token": "user-a", "chatProfile": "BTC", "sessionId": "client-a"},
    )
    await app_module.on_connection_successful(sid2)

    resp = await http_client.get(f"/api/messages/{conv_id}?token=user-a")
    assert resp.status_code == 200
    body = resp.json()
    assert body.get("conversationId") == conv_id
    contents = [
        p.get("body")
        for m in body.get("data", [])
        for p in (m.get("parts") or [])
        if p.get("type") == "text"
    ]
    assert "hello" in contents
    assert "assistant-reply" in contents


@pytest.mark.asyncio
async def test_cross_workspace_chat_messages_denied(
    monkeypatch: pytest.MonkeyPatch,
    http_client,
):
    fake_db = _FakePersistenceDB()

    def _fake_require_auth(auth):
        token = (auth or {}).get("token", "")
        sub = token or "user-a"
        return {"sub": sub, "name": sub}

    monkeypatch.setattr(app_module, "require_auth", _fake_require_auth)
    monkeypatch.setattr(app_module, "get_database", AsyncMock(return_value=fake_db))

    # Create a conversation for user-a workspace
    id_a = await fake_db.bootstrap_user_identity(external_id="user-a", claims={"sub": "user-a"})
    conv_id = await fake_db.ensure_v2_conversation(
        workspace_id=id_a["workspace_id"],
        user_id=id_a["user_id"],
        asset_symbol="BTC",
        chat_id="chat-a",
    )
    assert conv_id
    await fake_db.append_v2_message(
        conversation_id=conv_id,
        role="user",
        content="private-message",
        sender_user_id=id_a["user_id"],
        request_id="req-a",
        stream_status="created",
    )

    # user-b must not resolve user-a chat by chatId endpoint
    resp = await http_client.get("/api/chat/chat-a/messages?token=user-b")
    assert resp.status_code == 404

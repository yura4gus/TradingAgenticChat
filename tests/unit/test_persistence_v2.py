from __future__ import annotations

import asyncio
import sys
from unittest.mock import AsyncMock

import pytest

if sys.version_info < (3, 11):
    pytest.skip("persistence v2 tests require Python 3.11+", allow_module_level=True)

from runtime.session.adapter import bind_sid, session, unbind_sid


class _FakeDB:
    def __init__(self) -> None:
        self.ensure_v2_conversation = AsyncMock(return_value="conv-uuid-1")
        self.append_v2_message = AsyncMock(return_value="msg-uuid-1")
        self.append_v2_message_chunk = AsyncMock(return_value=True)
        self.finalize_v2_message = AsyncMock(return_value=True)
        self.upsert_v2_request_state = AsyncMock(return_value="req-uuid-1")
        self.append_v2_request_record = AsyncMock(return_value=True)
        self.append_v2_llm_transaction = AsyncMock(return_value=True)
        self.append_message = AsyncMock(return_value=True)


@pytest.fixture(autouse=True)
def _session_scope():
    if hasattr(session, "create"):
        session.create("sid-persist-v2")
    bind_sid("sid-persist-v2")
    yield
    unbind_sid()
    if hasattr(session, "destroy"):
        session.destroy("sid-persist-v2")


@pytest.mark.asyncio
async def test_get_or_create_conversation_id_uses_cache(monkeypatch: pytest.MonkeyPatch):
    from chat import persistence_v2

    fake_db = _FakeDB()
    monkeypatch.setattr(persistence_v2, "get_database", AsyncMock(return_value=fake_db))

    session.set("workspace_id", "ws")
    session.set("user_id", "user")

    cid1 = await persistence_v2.get_or_create_conversation_id("BTC", "chat-1")
    cid2 = await persistence_v2.get_or_create_conversation_id("BTC", "chat-1")

    assert cid1 == "conv-uuid-1"
    assert cid2 == "conv-uuid-1"
    assert fake_db.ensure_v2_conversation.await_count == 1


@pytest.mark.asyncio
async def test_persist_user_message_writes_message(monkeypatch: pytest.MonkeyPatch):
    from chat import persistence_v2

    fake_db = _FakeDB()
    monkeypatch.setattr(persistence_v2, "get_database", AsyncMock(return_value=fake_db))

    session.set("workspace_id", "ws")
    session.set("user_id", "user")

    await persistence_v2.persist_user_message(
        content="hello",
        asset_symbol="ETH",
        chat_id="chat-eth",
        request_id="req-1",
    )

    assert fake_db.upsert_v2_request_state.await_count == 1
    assert fake_db.append_v2_message.await_count == 1


@pytest.mark.asyncio
async def test_persist_request_record_writes(monkeypatch: pytest.MonkeyPatch):
    from chat import persistence_v2

    fake_db = _FakeDB()
    monkeypatch.setattr(persistence_v2, "get_database", AsyncMock(return_value=fake_db))
    monkeypatch.setattr(
        persistence_v2,
        "get_or_create_conversation_id",
        AsyncMock(return_value="conv-uuid-1"),
    )

    session.set("workspace_id", "ws")
    payload = {"requestId": "req-22", "completionSummary": "done"}
    await persistence_v2.persist_request_record(payload, asset_symbol="BTC")

    assert fake_db.upsert_v2_request_state.await_count == 1
    assert fake_db.append_v2_request_record.await_count == 1


@pytest.mark.asyncio
async def test_stream_lifecycle_roundtrip(monkeypatch: pytest.MonkeyPatch):
    from chat import persistence_v2

    fake_db = _FakeDB()
    monkeypatch.setattr(persistence_v2, "get_database", AsyncMock(return_value=fake_db))
    monkeypatch.setattr(
        persistence_v2,
        "get_or_create_conversation_id",
        AsyncMock(return_value="conv-uuid-1"),
    )

    class _Asset:
        symbol = "BTC"

    session.set("asset", _Asset())
    session.set("workspace_id", "ws")
    session.set("user_id", "user")

    msg_id = await persistence_v2.start_assistant_message_stream(request_id="req-stream")
    assert msg_id == "msg-uuid-1"

    await persistence_v2.append_assistant_message_chunk(
        request_id="req-stream",
        chunk="hello",
    )
    await persistence_v2.finalize_assistant_message(request_id="req-stream")

    assert fake_db.append_v2_message.await_count == 1
    assert fake_db.append_v2_message_chunk.await_count == 1
    assert fake_db.finalize_v2_message.await_count == 1


@pytest.mark.asyncio
async def test_legacy_dual_write_default_off(monkeypatch: pytest.MonkeyPatch):
    from chat import persistence_v2
    from chat.feature_flags import flags

    fake_db = _FakeDB()
    monkeypatch.setattr(persistence_v2, "get_database", AsyncMock(return_value=fake_db))

    session.set("workspace_id", "ws")
    session.set("user_id", "user")
    session.set("server_session_id", "sid-1")

    flags.clear_overrides()
    await persistence_v2.persist_user_message(
        content="hello",
        asset_symbol="ETH",
        chat_id="chat-eth",
        request_id="req-legacy-off",
    )
    assert fake_db.append_message.await_count == 0


@pytest.mark.asyncio
async def test_legacy_dual_write_enabled(monkeypatch: pytest.MonkeyPatch):
    from chat import persistence_v2
    from chat.feature_flags import flags

    fake_db = _FakeDB()
    monkeypatch.setattr(persistence_v2, "get_database", AsyncMock(return_value=fake_db))

    session.set("workspace_id", "ws")
    session.set("user_id", "user")
    session.set("server_session_id", "sid-2")

    flags.override("legacy_chat_history_dual_write", True)
    try:
        await persistence_v2.persist_user_message(
            content="hello",
            asset_symbol="ETH",
            chat_id="chat-eth",
            request_id="req-legacy-on",
        )
    finally:
        flags.clear_overrides()

    assert fake_db.append_message.await_count == 1


@pytest.mark.asyncio
async def test_request_record_write_path_load_smoke_idempotent(monkeypatch: pytest.MonkeyPatch):
    from chat import persistence_v2

    class _IdempotentFakeDB(_FakeDB):
        def __init__(self) -> None:
            super().__init__()
            self._lock = asyncio.Lock()
            self.inserted_keys: set[str] = set()
            self.total_attempts = 0
            self.total_inserts = 0
            self.append_v2_request_record = self._append_v2_request_record

        async def _append_v2_request_record(
            self,
            *,
            request_id: str,
            conversation_id: str,
            workspace_id: str,
            payload: dict,
        ) -> bool:
            key = str(payload.get("idempotencyKey") or "")
            async with self._lock:
                self.total_attempts += 1
                if key in self.inserted_keys:
                    return True
                self.inserted_keys.add(key)
                self.total_inserts += 1
            return True

    fake_db = _IdempotentFakeDB()
    monkeypatch.setattr(persistence_v2, "get_database", AsyncMock(return_value=fake_db))
    monkeypatch.setattr(
        persistence_v2,
        "get_or_create_conversation_id",
        AsyncMock(return_value="conv-uuid-1"),
    )

    session.set("workspace_id", "ws")
    payload = {
        "requestId": "req-load-1",
        "idempotencyKey": "idem-load-1",
        "completionSummary": "done",
    }

    await asyncio.gather(
        *[persistence_v2.persist_request_record(dict(payload), asset_symbol="") for _ in range(100)]
    )

    assert fake_db.total_attempts == 100
    assert fake_db.total_inserts == 1

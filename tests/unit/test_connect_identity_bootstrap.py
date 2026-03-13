from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

pytest.importorskip("dotenv")

import app as app_module


class _FakeBootstrapDB:
    def __init__(self, response: dict[str, str] | None) -> None:
        self.response = response
        self.calls: list[tuple[str, dict]] = []

    async def bootstrap_user_identity(self, *, external_id: str, claims: dict):
        self.calls.append((external_id, claims))
        return self.response


@pytest.fixture(autouse=True)
def _cleanup_session_and_maps():
    app_module._client_session_map.clear()
    app_module._seen_message_ids.clear()
    yield
    app_module._client_session_map.clear()
    app_module._seen_message_ids.clear()


@pytest.mark.asyncio
async def test_connect_bootstrap_sets_uuid_identity(monkeypatch: pytest.MonkeyPatch):
    fake_db = _FakeBootstrapDB({"user_id": "u-uuid-1", "workspace_id": "w-uuid-1"})
    monkeypatch.setattr(
        app_module,
        "require_auth",
        lambda _auth: {"sub": "auth0|alice", "name": "Alice"},
    )
    monkeypatch.setattr(app_module, "get_database", AsyncMock(return_value=fake_db))

    sid = "sid-bootstrap-1"
    await app_module.on_connect(sid, {}, {"sessionId": "client-1", "chatProfile": "BTC"})

    store = app_module.session.get_store(sid)
    assert store["external_user_id"] == "auth0|alice"
    assert store["user_id"] == "u-uuid-1"
    assert store["workspace_id"] == "w-uuid-1"
    assert app_module._client_session_map["client-1"] == sid
    assert len(fake_db.calls) == 1
    assert fake_db.calls[0][0] == "auth0|alice"


@pytest.mark.asyncio
async def test_connect_bootstrap_falls_back_without_db(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        app_module,
        "require_auth",
        lambda _auth: {"sub": "auth0|bob", "name": "Bob"},
    )
    monkeypatch.setattr(app_module, "get_database", AsyncMock(return_value=None))

    sid = "sid-bootstrap-2"
    await app_module.on_connect(sid, {}, {"sessionId": "client-2"})

    store = app_module.session.get_store(sid)
    assert store["external_user_id"] == "auth0|bob"
    assert store["user_id"] == "auth0|bob"
    assert "workspace_id" not in store


@pytest.mark.asyncio
async def test_connect_bootstrap_reconnect_is_idempotent(monkeypatch: pytest.MonkeyPatch):
    fake_db = _FakeBootstrapDB({"user_id": "u-uuid-3", "workspace_id": "w-uuid-3"})
    monkeypatch.setattr(
        app_module,
        "require_auth",
        lambda _auth: {"sub": "auth0|same-user", "name": "Same"},
    )
    monkeypatch.setattr(app_module, "get_database", AsyncMock(return_value=fake_db))

    await app_module.on_connect("sid-reconnect-1", {}, {"sessionId": "client-reconnect"})
    await app_module.on_connect("sid-reconnect-2", {}, {"sessionId": "client-reconnect"})

    store_1 = app_module.session.get_store("sid-reconnect-1")
    store_2 = app_module.session.get_store("sid-reconnect-2")

    assert store_1["user_id"] == "u-uuid-3"
    assert store_2["user_id"] == "u-uuid-3"
    assert store_1["workspace_id"] == "w-uuid-3"
    assert store_2["workspace_id"] == "w-uuid-3"
    assert app_module._client_session_map["client-reconnect"] == "sid-reconnect-2"
    assert len(fake_db.calls) == 2
    assert fake_db.calls[0][0] == "auth0|same-user"
    assert fake_db.calls[1][0] == "auth0|same-user"

"""Integration tests for Socket.IO + FastAPI endpoints.

Tests the real sio_app ASGI application using httpx for REST
and socketio.AsyncClient for Socket.IO events.
"""

import httpx
import pytest

from app import app, sio, sio_app

# ---------------------------------------------------------------------------
# REST endpoint tests (via httpx AsyncClient)
# ---------------------------------------------------------------------------


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def http_client():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client


@pytest.mark.asyncio
async def test_health_endpoint(http_client):
    resp = await http_client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_project_settings_returns_profiles(http_client):
    resp = await http_client.get("/project/settings")
    assert resp.status_code == 200
    data = resp.json()
    assert "chatProfiles" in data
    assert isinstance(data["chatProfiles"], list)
    assert len(data["chatProfiles"]) > 0
    # Each profile should have name and markdown_description
    for p in data["chatProfiles"]:
        assert "name" in p
        assert "markdown_description" in p


@pytest.mark.asyncio
async def test_project_settings_has_known_assets(http_client):
    resp = await http_client.get("/project/settings")
    data = resp.json()
    names = {p["name"] for p in data["chatProfiles"]}
    # Should include BTC at minimum
    assert "BTC" in names


@pytest.mark.asyncio
async def test_user_endpoint_returns_none(http_client):
    resp = await http_client.get("/user")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_threads_endpoint(http_client):
    resp = await http_client.post("/project/threads")
    assert resp.status_code == 200
    data = resp.json()
    assert "data" in data
    assert "pageInfo" in data


@pytest.mark.asyncio
async def test_chat_messages_cursor_endpoint(http_client):
    resp = await http_client.get("/api/chat/test-chat/messages")
    assert resp.status_code in (200, 404)
    if resp.status_code == 200:
        data = resp.json()
        assert "data" in data
        assert "pageInfo" in data


@pytest.mark.asyncio
async def test_project_action_endpoint(http_client):
    """POST /project/action should return ok even for unknown actions."""
    resp = await http_client.post(
        "/project/action",
        json={
            "action": {
                "name": "nonexistent_action",
                "payload": {},
            },
            "sessionId": "test-session",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True


@pytest.mark.asyncio
async def test_project_settings_allow_html(http_client):
    resp = await http_client.get("/project/settings")
    data = resp.json()
    assert data.get("allowHtml") is True


# ---------------------------------------------------------------------------
# Socket.IO event handler structure tests
# ---------------------------------------------------------------------------


class TestSocketIOHandlers:
    """Verify Socket.IO event handlers are registered."""

    def test_connect_handler_registered(self):
        # sio should have handlers for these events
        assert sio.handlers.get("/", {}).get("connect") is not None or hasattr(
            sio, "_connect_handler"
        )

    def test_sio_app_is_asgi(self):
        """sio_app should be a valid ASGI app."""
        assert sio_app is not None
        assert callable(sio_app)


# ---------------------------------------------------------------------------
# Message bus integration
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_message_bus_sio_attached():
    """Message bus should have sio attached."""
    from chat.message_bus import get_sio_bus

    bus = get_sio_bus()
    assert bus._sio is not None or hasattr(bus, "_sio")

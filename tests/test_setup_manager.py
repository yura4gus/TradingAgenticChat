"""Tests for SetupManager — unified setup state machine."""

from __future__ import annotations

import asyncio
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.fixture(autouse=True)
def _chainlit_mock():
    """Install a chainlit mock for all tests."""
    store: dict = {}
    cl = MagicMock()
    cl.user_session = MagicMock()
    cl.user_session.get = MagicMock(side_effect=lambda key, default=None: store.get(key, default))
    cl.user_session.set = MagicMock(side_effect=lambda key, value: store.__setitem__(key, value))
    cl._store = store

    def _decorator(_fn=None):
        def wrap(fn):
            return fn
        if callable(_fn):
            return _fn
        return wrap

    cl.on_chat_start = _decorator
    cl.on_chat_end = _decorator
    cl.on_message = _decorator
    cl.set_chat_profiles = _decorator
    cl.action_callback = lambda _name: _decorator
    cl.ChatProfile = MagicMock

    step_mock = MagicMock()
    step_mock.__aenter__ = AsyncMock(return_value=step_mock)
    step_mock.__aexit__ = AsyncMock(return_value=False)
    cl.Step = MagicMock(return_value=step_mock)

    sys.modules["chainlit"] = cl

    # Clear module caches so setup_manager reimports with mock
    sys.modules.pop("chat.setup_manager", None)
    sys.modules.pop("chat.session_state", None)
    sys.modules.pop("chat.handlers", None)

    yield cl, store

    # Cleanup
    sys.modules.pop("chat.setup_manager", None)


@pytest.fixture()
def mgr(_chainlit_mock):
    cl, store = _chainlit_mock
    # Ensure session_state backend is mocked
    import chat.session_state as ss
    ss._backend = MagicMock()
    ss._backend.save_coin_context = AsyncMock()
    ss._backend.restore_coin_context = AsyncMock(return_value={})

    from chat.setup_manager import SetupManager
    return SetupManager(), store


def test_cancel_active_setup(mgr):
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "active", "executionStatus": "running"}
    }
    result = asyncio.run(sm.cancel_setup("p1", source="test"))
    assert result is True
    assert store["trade_setups"]["p1"]["status"] == "cancelled"
    assert store["trade_setups"]["p1"]["executionStatus"] == "cancelled"
    assert store["trade_setups"]["p1"]["_setup_version"] >= 1


def test_cancel_is_idempotent(mgr):
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "cancelled", "executionStatus": "cancelled"}
    }
    result = asyncio.run(sm.cancel_setup("p1", source="test"))
    assert result is False


def test_cancel_nonexistent(mgr):
    sm, store = mgr
    store["trade_setups"] = {}
    result = asyncio.run(sm.cancel_setup("missing", source="test"))
    assert result is False


def test_cancel_executed_returns_false(mgr):
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "executed", "executionStatus": "filled"}
    }
    result = asyncio.run(sm.cancel_setup("p1", source="test"))
    assert result is False


def test_cancel_clears_pending_plan(mgr):
    from types import SimpleNamespace
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "active", "executionStatus": "running"}
    }
    store["pending_plan"] = SimpleNamespace(plan_id="p1")
    asyncio.run(sm.cancel_setup("p1", source="test"))
    assert store["pending_plan"] is None


def test_close_active_setup(mgr):
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "executed", "executionStatus": "filled"}
    }
    result = asyncio.run(sm.close_setup("p1"))
    assert result is True
    assert store["trade_setups"]["p1"]["status"] == "expired"
    assert "closedAt" in store["trade_setups"]["p1"]


def test_close_is_idempotent(mgr):
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "expired", "executionStatus": "closed"}
    }
    result = asyncio.run(sm.close_setup("p1"))
    assert result is False


def test_confirm_setup(mgr):
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "draft", "executionStatus": "pending"}
    }
    result = asyncio.run(sm.confirm_setup("p1"))
    assert result is True
    assert store["trade_setups"]["p1"]["status"] == "active"
    assert store["trade_setups"]["p1"]["executionStatus"] == "running"
    assert store["trade_setups"]["p1"]["confirmed"] is True


def test_confirm_terminal_returns_false(mgr):
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "cancelled"}
    }
    result = asyncio.run(sm.confirm_setup("p1"))
    assert result is False


def test_mark_executed(mgr):
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "active", "executionStatus": "running"}
    }
    store["pending_plan"] = None
    result = asyncio.run(sm.mark_executed("p1", "pos-123"))
    assert result is True
    assert store["trade_setups"]["p1"]["status"] == "executed"
    assert store["trade_setups"]["p1"]["executionStatus"] == "filled"
    assert store["trade_setups"]["p1"]["positionId"] == "pos-123"


def test_mark_executed_cancel_wins(mgr):
    """If cancelled concurrently, mark_executed should return False."""
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "cancelled", "executionStatus": "cancelled"}
    }
    result = asyncio.run(sm.mark_executed("p1", "pos-123"))
    assert result is False
    assert store["trade_setups"]["p1"]["status"] == "cancelled"


def test_mark_failed(mgr):
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "active", "executionStatus": "running"}
    }
    result = asyncio.run(sm.mark_failed("p1"))
    assert result is True
    assert store["trade_setups"]["p1"]["executionStatus"] == "failed"
    assert store["trade_setups"]["p1"]["status"] == "confirmed"


def test_mark_failed_cancel_wins(mgr):
    """If cancelled concurrently, mark_failed should NOT overwrite status."""
    sm, store = mgr
    store["trade_setups"] = {
        "p1": {"planId": "p1", "asset": "ETH", "status": "cancelled", "executionStatus": "cancelled"}
    }
    result = asyncio.run(sm.mark_failed("p1"))
    assert result is True
    assert store["trade_setups"]["p1"]["status"] == "cancelled"
    assert store["trade_setups"]["p1"]["executionStatus"] == "failed"

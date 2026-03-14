"""Tests for SetupManager — unified setup state machine."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from runtime.session.adapter import bind_sid, session, unbind_sid


@pytest.fixture(autouse=True)
def _session_setup():
    """Bind a session for each test."""
    adapter = session
    if hasattr(adapter, "create"):
        adapter.create("setup-test")
    bind_sid("setup-test")
    yield
    unbind_sid()
    if hasattr(adapter, "destroy"):
        adapter.destroy("setup-test")


@pytest.fixture()
def store():
    """Return the backing dict for direct key access."""
    return session.get_store("setup-test")


@pytest.fixture()
def mgr(store):
    # Ensure session_state backend is mocked
    import runtime.session.state as ss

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
        "p1": {
            "planId": "p1",
            "asset": "ETH",
            "status": "cancelled",
            "executionStatus": "cancelled",
        }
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
    store["trade_setups"] = {"p1": {"planId": "p1", "asset": "ETH", "status": "cancelled"}}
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
        "p1": {
            "planId": "p1",
            "asset": "ETH",
            "status": "cancelled",
            "executionStatus": "cancelled",
        }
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
        "p1": {
            "planId": "p1",
            "asset": "ETH",
            "status": "cancelled",
            "executionStatus": "cancelled",
        }
    }
    result = asyncio.run(sm.mark_failed("p1"))
    assert result is True
    assert store["trade_setups"]["p1"]["status"] == "cancelled"
    assert store["trade_setups"]["p1"]["executionStatus"] == "failed"

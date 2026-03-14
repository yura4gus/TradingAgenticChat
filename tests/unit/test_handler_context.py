"""Tests for chat.handler_context — structured handler entry/exit logging."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest

from runtime.requests.context import HandlerContext, _extract_request_meta, handler_span
from runtime.session.adapter import bind_sid, session, unbind_sid


@pytest.fixture(autouse=True)
def _session_setup():
    adapter = session
    if hasattr(adapter, "create"):
        adapter.create("ctx-test-sid")
    bind_sid("ctx-test-sid")
    yield
    unbind_sid()
    if hasattr(adapter, "destroy"):
        adapter.destroy("ctx-test-sid")


def test_extract_request_meta_from_params():
    params = {
        "__request_id": "req-abc",
        "__request_kind": "sentiment",
        "__asset_symbol": "ETH",
    }
    rid, kind, symbol = _extract_request_meta(params, "fallback")
    assert rid == "req-abc"
    assert kind == "sentiment"
    assert symbol == "ETH"


def test_extract_request_meta_fallback():
    rid, kind, symbol = _extract_request_meta(None, "dashboard")
    assert len(rid) == 10  # generated UUID hex
    assert kind == "dashboard"
    assert symbol == ""


def test_extract_request_meta_empty_strings():
    params = {"__request_id": "  ", "__request_kind": "", "__asset_symbol": ""}
    rid, kind, symbol = _extract_request_meta(params, "fallback")
    assert len(rid) == 10  # generated, since whitespace-only
    assert kind == "fallback"
    assert symbol == ""


def test_handler_context_log_extra():
    ctx = HandlerContext(
        handler="sentiment",
        request_id="req-123",
        request_kind="sentiment",
        asset_symbol="BTC",
        trace_id="trace-abc",
        sid="sid-xyz",
    )
    extra = ctx.log_extra()
    assert extra["handler"] == "sentiment"
    assert extra["request_id"] == "req-123"
    assert extra["asset"] == "BTC"
    assert extra["trace_id"] == "trace-abc"
    assert extra["sid"] == "sid-xyz"


def test_handler_span_success():
    asset = MagicMock()
    asset.symbol = "ETH"
    params = {"__request_id": "req-ok", "__request_kind": "whale_tracker"}

    async def run():
        async with handler_span("whale_tracker", asset, params) as ctx:
            assert ctx.handler == "whale_tracker"
            assert ctx.request_id == "req-ok"
            assert ctx.request_kind == "whale_tracker"
            assert ctx.asset_symbol == "ETH"
        return True

    result = asyncio.run(run())
    assert result is True


def test_handler_span_error_propagates():
    asset = MagicMock()
    asset.symbol = "BTC"

    async def run():
        with pytest.raises(ValueError, match="test error"):
            async with handler_span("analyze", asset) as ctx:
                raise ValueError("test error")

    asyncio.run(run())


def test_handler_span_no_asset():
    async def run():
        async with handler_span("model_info") as ctx:
            assert ctx.asset_symbol == "-"
            assert ctx.handler == "model_info"

    asyncio.run(run())


def test_handler_span_asset_from_params():
    params = {"__request_id": "req-1", "__asset_symbol": "SOL"}

    async def run():
        async with handler_span("dashboard", params=params) as ctx:
            assert ctx.asset_symbol == "SOL"

    asyncio.run(run())

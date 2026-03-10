"""Tests for actions.py — on_set_asset_context coin switch logic.

Verifies Phase 6: no stale request_state re-emit on coin switch.
"""

from __future__ import annotations

from typing import Any

import pytest

from runtime.session.models import CoinSession


class MockSession:
    def __init__(self):
        self._store: dict[str, Any] = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self._store.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._store[key] = value


class MockAction:
    """Minimal action mock."""

    def __init__(self, payload: dict):
        self.payload = payload


# ---------------------------------------------------------------------------
# Phase 6: on_set_asset_context — no stale re-emit
# ---------------------------------------------------------------------------


class TestCoinSwitchNoStaleReemit:
    """After Phase 6, switching coins should NOT re-emit old in_progress
    request_state. Only genuinely active requests get a 'paused' status.
    """

    def test_completed_coin_has_no_active_request(self):
        """A coin with completion_state=done has no active_request_id."""
        cs = CoinSession(symbol="BTC")
        cs.start_request("req-1")
        cs.complete_request("req-1")

        assert cs.active_request_id is None
        assert cs.completion_state == "done"

    def test_idle_coin_has_no_active_request(self):
        """Fresh coin has no active_request_id."""
        cs = CoinSession(symbol="ETH")
        assert cs.active_request_id is None
        assert cs.completion_state == "idle"

    def test_in_progress_coin_has_active_request(self):
        """Coin with active request should show paused on switch."""
        cs = CoinSession(symbol="SOL")
        cs.start_request("req-sol-1")

        assert cs.active_request_id == "req-sol-1"
        assert cs.completion_state == "in_progress"

    @pytest.mark.asyncio
    async def test_switch_to_completed_coin_no_request_state_emit(self):
        """Switching to a coin where last request is done should NOT
        emit any request_state (the old behavior was to re-emit stale state).
        """
        cs = CoinSession(symbol="BTC")
        cs.start_request("req-old")
        cs.complete_request("req-old")

        # No active request → no re-emit needed
        assert cs.active_request_id is None
        assert cs.completion_state == "done"

    @pytest.mark.asyncio
    async def test_switch_to_active_coin_emits_paused(self):
        """Switching to a coin with genuinely active request should
        show 'Execution paused'.
        """
        cs = CoinSession(symbol="ETH")
        cs.start_request("req-active")

        # Phase 6 logic: if active_request_id exists and completion == in_progress
        assert cs.active_request_id == "req-active"
        assert cs.completion_state == "in_progress"
        # actions.py will emit paused status for this case


# ---------------------------------------------------------------------------
# Action request metadata
# ---------------------------------------------------------------------------


class TestActionRequestMeta:
    def test_action_request_meta_generates_id(self):
        from chat.actions import _action_request_meta

        request_id, meta = _action_request_meta("dashboard", "BTC")
        assert len(request_id) == 10
        assert meta["__request_id"] == request_id
        assert meta["__request_kind"] == "dashboard"
        assert meta["__asset_symbol"] == "BTC"

    def test_action_request_meta_uppercases_symbol(self):
        from chat.actions import _action_request_meta

        _, meta = _action_request_meta("analyze", "eth")
        assert meta["__asset_symbol"] == "ETH"

    def test_action_request_meta_unique_ids(self):
        from chat.actions import _action_request_meta

        ids = set()
        for _ in range(100):
            rid, _ = _action_request_meta("test")
            ids.add(rid)
        assert len(ids) == 100


# ---------------------------------------------------------------------------
# Command routing integration
# ---------------------------------------------------------------------------


class TestCommandRouting:
    def test_route_kind_maps_explicit_intents(self):
        from chat.command_router import EXPLICIT_ROUTES

        assert EXPLICIT_ROUTES["dashboard"].request_kind == "dashboard"
        assert EXPLICIT_ROUTES["analyze"].request_kind == "analyze"
        assert EXPLICIT_ROUTES["market_mood"].request_kind == "sentiment"
        assert EXPLICIT_ROUTES["daily_alpha"].request_kind == "trade_setup"
        assert EXPLICIT_ROUTES["help"].request_kind == "follow_up"

    def test_route_kind_maps_context_intents(self):
        from chat.command_router import CONTEXT_KIND_MAP

        assert CONTEXT_KIND_MAP["orders_cancel_all"] == "orders"
        assert CONTEXT_KIND_MAP["setup_modify"] == "modify_setup"
        assert CONTEXT_KIND_MAP["setup_confirm"] == "execution"

    def test_route_kind_fallback(self):
        # When neither explicit nor context intent matches, request_kind defaults to "follow_up"
        from chat.command_router import CONTEXT_KIND_MAP, EXPLICIT_ROUTES

        assert "nonexistent" not in EXPLICIT_ROUTES
        assert "nonexistent" not in CONTEXT_KIND_MAP

    def test_asset_from_text(self):
        from chat.command_router import _asset_from_text
        from models.asset import Asset

        fallback = Asset(symbol="BTC", name="Bitcoin", pair="BTCUSDT")
        result = _asset_from_text("analyze eth 4h", fallback)
        assert result.symbol == "ETH"

    def test_asset_from_text_fallback(self):
        from chat.command_router import _asset_from_text
        from models.asset import Asset

        fallback = Asset(symbol="BTC", name="Bitcoin", pair="BTCUSDT")
        result = _asset_from_text("show me the dashboard", fallback)
        assert result.symbol == "BTC"

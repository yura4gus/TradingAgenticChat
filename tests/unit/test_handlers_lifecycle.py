"""Tests for handlers.py — send_request_state, send_process_state, hydration.

Uses mocked session adapter and message bus to verify:
- Completion gate blocks emits after request done
- Per-coin process traces are isolated
- Hydration replays only terminal events
- Asset mismatch in send_widget blocks delivery (P0.1 fail-closed)
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from runtime.session.models import CoinSession

# ---------------------------------------------------------------------------
# Mock session adapter — in-memory dict
# ---------------------------------------------------------------------------


class MockSession:
    """Minimal session adapter mock for testing handlers."""

    def __init__(self):
        self._store: dict[str, Any] = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self._store.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._store[key] = value


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_session():
    return MockSession()


@pytest.fixture
def mock_bus():
    bus = AsyncMock()
    bus.send_state = AsyncMock()
    bus.send_widget = AsyncMock()
    bus.send_message = AsyncMock()
    return bus


@pytest.fixture
def coin_sessions():
    """Pre-created coin sessions for BTC and ETH."""
    return {
        "BTC": CoinSession(symbol="BTC"),
        "ETH": CoinSession(symbol="ETH"),
    }


# ---------------------------------------------------------------------------
# send_coin_state_replay — Phase 4 hydration filter
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_coin_state_replay_skips_in_progress(
    mock_session, mock_bus, coin_sessions
):
    """send_coin_state_replay should skip in_progress events."""
    cs = coin_sessions["BTC"]
    cs.buffer_state_event(
        {
            "event": "request_state",
            "requestId": "req-1",
            "status": "in_progress",
            "stage": "Building",
        }
    )
    cs.buffer_state_event(
        {
            "event": "process_state",
            "requestId": "req-1",
            "status": "in_progress",
            "stage": "Collecting",
        }
    )
    cs.buffer_state_event(
        {
            "event": "request_state",
            "requestId": "req-1",
            "status": "done",
            "stage": "Done",
        }
    )

    with (
        patch("chat.handlers.hydration.bus", mock_bus),
        patch(
            "runtime.session.state.get_coin_session",
            return_value=cs,
        ),
    ):
        from chat.handlers import send_coin_state_replay

        count = await send_coin_state_replay("BTC")

    # Only the done event should be replayed (in_progress skipped)
    assert count == 1
    call_args = mock_bus.send_state.call_args_list
    assert len(call_args) == 1
    payload = call_args[0][0][0]
    assert payload["status"] == "done"
    assert payload["isHydration"] is True


@pytest.mark.asyncio
async def test_coin_state_replay_tags_hydration(
    mock_session, mock_bus, coin_sessions
):
    """All replayed events should have isHydration=True."""
    cs = coin_sessions["ETH"]
    cs.buffer_state_event(
        {
            "event": "credits_state",
            "status": "ok",
        }
    )
    cs.buffer_state_event(
        {
            "event": "request_state",
            "requestId": "req-2",
            "status": "done",
            "stage": "Complete",
        }
    )

    with (
        patch("chat.handlers.hydration.bus", mock_bus),
        patch(
            "runtime.session.state.get_coin_session",
            return_value=cs,
        ),
    ):
        from chat.handlers import send_coin_state_replay

        count = await send_coin_state_replay("ETH")

    assert count == 2
    for call in mock_bus.send_state.call_args_list:
        payload = call[0][0]
        assert payload.get("isHydration") is True


@pytest.mark.asyncio
async def test_coin_state_replay_empty_session(
    mock_session, mock_bus, coin_sessions
):
    """Empty CoinSession should replay 0 events."""
    cs = coin_sessions["BTC"]

    with (
        patch("chat.handlers.hydration.bus", mock_bus),
        patch(
            "runtime.session.state.get_coin_session",
            return_value=cs,
        ),
    ):
        from chat.handlers import send_coin_state_replay

        count = await send_coin_state_replay("BTC")

    assert count == 0
    mock_bus.send_state.assert_not_called()


# ---------------------------------------------------------------------------
# Completion gate — CoinSession integration
# ---------------------------------------------------------------------------


class TestCompletionGateIntegration:
    def test_gate_blocks_after_done(self):
        """After complete_request, is_request_active returns False."""
        cs = CoinSession(symbol="BTC")
        cs.start_request("req-1")
        assert cs.is_request_active("req-1") is True

        cs.complete_request("req-1")
        assert cs.is_request_active("req-1") is False

        # New request starts
        cs.start_request("req-2")
        assert cs.is_request_active("req-2") is True
        assert cs.is_request_active("req-1") is False

    def test_state_events_compacted_after_done(self):
        """complete_request triggers compact_state_events."""
        cs = CoinSession(symbol="ETH")
        cs.start_request("req-1")
        for i in range(10):
            cs.buffer_state_event(
                {
                    "requestId": "req-1",
                    "event": "request_state",
                    "status": "in_progress",
                    "stage": f"stage-{i}",
                }
            )
        cs.buffer_state_event(
            {
                "requestId": "req-1",
                "event": "request_state",
                "status": "done",
                "stage": "final",
            }
        )

        cs.complete_request("req-1")

        matching = [
            e for e in cs.state_events if e.get("requestId") == "req-1"
        ]
        assert len(matching) == 1
        assert matching[0]["status"] == "done"


# ---------------------------------------------------------------------------
# Per-coin process traces — Phase 2
# ---------------------------------------------------------------------------


class TestPerCoinProcessTraces:
    def test_traces_dont_leak_between_coins(self):
        btc = CoinSession(symbol="BTC")
        eth = CoinSession(symbol="ETH")

        btc.process_traces["req-btc"] = {
            "requestKind": "dashboard",
            "stages": ["collecting", "building"],
            "status": "done",
        }

        eth.process_traces["req-eth"] = {
            "requestKind": "analyze",
            "stages": ["analyzing"],
            "status": "in_progress",
        }

        # BTC should not see ETH traces
        assert "req-eth" not in btc.process_traces
        assert "req-btc" not in eth.process_traces

    def test_traces_persist_in_serialization(self):
        cs = CoinSession(symbol="SOL")
        cs.process_traces["req-sol"] = {
            "requestKind": "sentiment",
            "stages": ["mood"],
            "status": "done",
        }

        data = cs.to_dict()
        restored = CoinSession.from_dict("SOL", data)

        assert restored.process_traces == cs.process_traces
        assert restored.process_traces["req-sol"]["status"] == "done"


# ---------------------------------------------------------------------------
# send_full_hydration — Phase 4
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_full_hydration_replays_widgets_and_states(
    mock_session, mock_bus
):
    """send_full_hydration should replay widgets + terminal state events."""
    cs = CoinSession(symbol="BTC")
    cs.append_widget(
        {"html": "<div>widget1</div>", "widget_type": "DASHBOARD", "asset": "BTC"}
    )
    cs.buffer_state_event(
        {
            "event": "request_state",
            "requestId": "req-1",
            "status": "done",
            "stage": "Complete",
        }
    )

    with (
        patch("chat.handlers.hydration.bus", mock_bus),
        patch("chat.handlers.state_emitters.session", mock_session),
        patch("runtime.session.state.get_coin_session", return_value=cs),
    ):
        from chat.handlers import send_full_hydration

        count = await send_full_hydration("BTC")

    # 1 widget + 1 done event + 1 hydration_complete = 3 calls
    assert count >= 2  # at least widget + state event
    # Verify widget was sent
    assert mock_bus.send_widget.call_count >= 1

    # P1.1: Verify hydration_start event was emitted FIRST
    state_calls = mock_bus.send_state.call_args_list
    hydration_start_calls = [
        c for c in state_calls if c[0][0].get("event") == "hydration_start"
    ]
    assert len(hydration_start_calls) == 1
    assert hydration_start_calls[0][0][0]["isHydration"] is True
    assert hydration_start_calls[0][0][0]["assetSymbol"] == "BTC"
    # hydration_start should be the FIRST state event emitted
    assert state_calls[0][0][0]["event"] == "hydration_start"

    # Verify hydration_complete event was sent LAST
    hydration_complete_calls = [
        c for c in state_calls if c[0][0].get("event") == "hydration_complete"
    ]
    assert len(hydration_complete_calls) == 1
    assert hydration_complete_calls[0][0][0]["isHydration"] is True


# ---------------------------------------------------------------------------
# P0.1: send_widget fail-closed on asset mismatch
# ---------------------------------------------------------------------------


class _FakeAsset:
    """Minimal asset stub for typed_session mocking."""

    def __init__(self, symbol: str):
        self.symbol = symbol


@pytest.mark.asyncio
async def test_send_widget_blocks_on_mismatch(mock_bus):
    """send_widget must NOT send when widget asset != active asset."""
    eth_cs = CoinSession(symbol="ETH")

    with (
        patch("chat.handlers.widget_emitter.bus", mock_bus),
        patch("chat.handlers.widget_emitter.ts") as mock_ts,
        patch("runtime.session.state.get_coin_session", return_value=eth_cs),
    ):
        mock_ts.asset = _FakeAsset("BTC")  # active = BTC

        from chat.handlers.widget_emitter import send_widget

        await send_widget("<div>ETH chart</div>", "DASHBOARD", "ETH")

    # Widget must NOT be sent to the bus (wrong chat)
    mock_bus.send_widget.assert_not_called()


@pytest.mark.asyncio
async def test_send_widget_queues_to_correct_coin_session(mock_bus):
    """Mismatched widget should be queued to the correct CoinSession for hydration."""
    eth_cs = CoinSession(symbol="ETH")

    with (
        patch("chat.handlers.widget_emitter.bus", mock_bus),
        patch("chat.handlers.widget_emitter.ts") as mock_ts,
        patch(
            "runtime.session.state.get_coin_session",
            return_value=eth_cs,
        ),
    ):
        mock_ts.asset = _FakeAsset("BTC")

        from chat.handlers.widget_emitter import send_widget

        await send_widget("<div>ETH data</div>", "SNAPSHOT", "ETH")

    # Widget should be in ETH CoinSession's widget_stack
    assert len(eth_cs.widget_stack) == 1
    assert eth_cs.widget_stack[0]["widget_type"] == "SNAPSHOT"
    assert eth_cs.widget_stack[0]["asset"] == "ETH"


@pytest.mark.asyncio
async def test_send_widget_sends_when_asset_matches(mock_bus):
    """send_widget must send normally when widget asset == active asset."""
    btc_cs = CoinSession(symbol="BTC")

    with (
        patch("chat.handlers.widget_emitter.bus", mock_bus),
        patch("chat.handlers.widget_emitter.ts") as mock_ts,
        patch("runtime.session.state.get_coin_session", return_value=btc_cs),
    ):
        mock_ts.asset = _FakeAsset("BTC")

        from chat.handlers.widget_emitter import send_widget

        await send_widget("<div>BTC chart</div>", "DASHBOARD", "BTC")

    # Widget SHOULD be sent (asset matches)
    mock_bus.send_widget.assert_called_once()


@pytest.mark.asyncio
async def test_send_widget_sends_when_no_active_asset(mock_bus):
    """send_widget must send when there is no active asset (e.g. general context)."""
    with (
        patch("chat.handlers.widget_emitter.bus", mock_bus),
        patch("chat.handlers.widget_emitter.ts") as mock_ts,
    ):
        mock_ts.asset = None  # no active asset

        from chat.handlers.widget_emitter import send_widget

        await send_widget("<div>general</div>", "COMMAND_CATALOG", "")

    mock_bus.send_widget.assert_called_once()


@pytest.mark.asyncio
async def test_send_widget_sends_when_no_asset_on_widget(mock_bus):
    """send_widget with empty asset should always send (no mismatch possible)."""
    with (
        patch("chat.handlers.widget_emitter.bus", mock_bus),
        patch("chat.handlers.widget_emitter.ts") as mock_ts,
    ):
        mock_ts.asset = _FakeAsset("BTC")

        from chat.handlers.widget_emitter import send_widget

        await send_widget("<div>profile</div>", "PROFILE_UPDATE", "")

    mock_bus.send_widget.assert_called_once()


# ---------------------------------------------------------------------------
# chat_id — CoinSession persistence and wire protocol
# ---------------------------------------------------------------------------


class TestCoinSessionChatId:
    def test_chat_id_generated_on_creation(self):
        """New CoinSession should have a 12-char hex chat_id."""
        cs = CoinSession(symbol="BTC")
        assert cs.chat_id
        assert len(cs.chat_id) == 12
        assert all(c in "0123456789abcdef" for c in cs.chat_id)

    def test_chat_id_unique_per_session(self):
        """Each CoinSession should get a unique chat_id."""
        cs1 = CoinSession(symbol="BTC")
        cs2 = CoinSession(symbol="BTC")
        assert cs1.chat_id != cs2.chat_id

    def test_chat_id_persists_through_serialization(self):
        """chat_id should survive to_dict → from_dict round-trip."""
        cs = CoinSession(symbol="ETH")
        original_id = cs.chat_id

        data = cs.to_dict()
        assert data["chat_id"] == original_id

        restored = CoinSession.from_dict("ETH", data)
        assert restored.chat_id == original_id

    def test_chat_id_generated_on_restore_if_missing(self):
        """from_dict with no chat_id should generate a new one."""
        data: dict[str, Any] = {"positions": {}, "trade_setups": {}}
        restored = CoinSession.from_dict("SOL", data)
        assert restored.chat_id
        assert len(restored.chat_id) == 12


@pytest.mark.asyncio
async def test_send_chat_state_emits_correct_payload(mock_bus):
    """send_chat_state should emit chat_state event with chatId and assetSymbol."""
    cs = CoinSession(symbol="BTC")

    with (
        patch("chat.handlers.billing_emitter.bus", mock_bus),
        patch("runtime.session.state.get_coin_session", return_value=cs),
    ):
        from chat.handlers.billing_emitter import send_chat_state

        await send_chat_state(_FakeAsset("BTC"))

    mock_bus.send_state.assert_called_once()
    payload = mock_bus.send_state.call_args[0][0]
    assert payload["event"] == "chat_state"
    assert payload["chatId"] == cs.chat_id
    assert payload["assetSymbol"] == "BTC"


@pytest.mark.asyncio
async def test_resolve_chat_id_from_in_memory_sessions(mock_session):
    """resolve_chat_id_to_symbol should find chatId in in-memory sessions."""
    cs_btc = CoinSession(symbol="BTC")
    cs_eth = CoinSession(symbol="ETH")
    mock_session._store["coin_sessions"] = {"BTC": cs_btc, "ETH": cs_eth}

    with patch("runtime.session.state.session", mock_session):
        from runtime.session.state import resolve_chat_id_to_symbol

        result = await resolve_chat_id_to_symbol(cs_eth.chat_id)

    assert result == "ETH"


@pytest.mark.asyncio
async def test_resolve_chat_id_returns_none_for_unknown(mock_session):
    """resolve_chat_id_to_symbol should return None for unknown chatId."""
    mock_session._store["coin_sessions"] = {}

    mock_backend = AsyncMock()
    mock_backend.restore_coin_context = AsyncMock(return_value={})

    with (
        patch("runtime.session.state.session", mock_session),
        patch("runtime.session.state._backend", mock_backend),
        patch("runtime.session.state._get_user_id", return_value="test-user"),
    ):
        from runtime.session.state import resolve_chat_id_to_symbol

        result = await resolve_chat_id_to_symbol("nonexistent123")

    assert result is None

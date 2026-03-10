"""Race-condition and hydration regression tests for session/state pipeline."""

from __future__ import annotations

import asyncio
import importlib
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

if sys.version_info < (3, 11):
    pytest.skip("session race tests require Python 3.11+", allow_module_level=True)


@pytest.fixture()
def chainlit_mock():
    store: dict = {}

    cl = MagicMock()
    cl._store = store
    cl.user_session = MagicMock()
    cl.user_session.get = MagicMock(side_effect=lambda key, default=None: store.get(key, default))
    cl.user_session.set = MagicMock(side_effect=lambda key, value: store.__setitem__(key, value))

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

    def _message_factory(content: str = "", actions=None):
        msg = MagicMock()
        msg.content = content
        msg.actions = actions or []
        msg.send = AsyncMock()
        return msg

    cl.Message = _message_factory
    return cl


def _load_actions(chainlit_mock):
    sys.modules.pop("chat.actions", None)
    with pytest.MonkeyPatch.context() as mp:
        mp.setitem(sys.modules, "chainlit", chainlit_mock)
        return importlib.import_module("chat.actions")


def _load_session_state(chainlit_mock):
    sys.modules.pop("chat.session_state", None)
    with pytest.MonkeyPatch.context() as mp:
        mp.setitem(sys.modules, "chainlit", chainlit_mock)
        ss = importlib.import_module("chat.session_state")
        ss._backend._profiles.clear()
        ss._backend._coin_contexts.clear()
        ss._backend._rate_buckets.clear()
        return ss


def test_cancel_plan_is_idempotent(chainlit_mock):
    actions = _load_actions(chainlit_mock)
    store = chainlit_mock._store

    store["trade_setups"] = {
        "p1": {
            "planId": "p1",
            "asset": "ETH",
            "status": "active",
            "executionStatus": "running",
        }
    }
    store["pending_plan"] = SimpleNamespace(plan_id="p1", asset="ETH")

    actions.send_request_state = AsyncMock()
    actions.send_setup_state = AsyncMock()
    actions.send_flow_state = AsyncMock()
    actions.save_coin_context = AsyncMock()

    action = MagicMock()
    action.payload = {"value": "p1"}

    asyncio.run(actions.on_cancel_plan(action))
    asyncio.run(actions.on_cancel_plan(action))

    setup = store["trade_setups"]["p1"]
    assert setup["status"] == "cancelled"
    assert setup["executionStatus"] == "cancelled"

    done_calls = [
        c for c in actions.send_request_state.await_args_list if c.kwargs.get("status") == "done"
    ]
    assert len(done_calls) == 2
    assert all(c.args[0] == "Setup cancelled" for c in done_calls)


def test_coin_switch_prefers_replay_over_fallback_resend(chainlit_mock):
    actions = _load_actions(chainlit_mock)
    store = chainlit_mock._store

    eth = SimpleNamespace(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")
    btc = SimpleNamespace(symbol="BTC", name="Bitcoin", chain="bitcoin", pair="BTC/USDT")
    actions.KNOWN_ASSETS = {"ETH": eth, "BTC": btc}

    store["asset"] = eth
    store["profile"] = MagicMock()
    store["request_states_by_coin"] = {
        "BTC": {
            "requestId": "r-btc",
            "requestKind": "dashboard",
            "stage": "Collecting context",
            "status": "in_progress",
            "progress": 30,
            "assetSymbol": "BTC",
            "updatedAt": "2026-03-10T00:00:00+00:00",
        }
    }

    def _init_session_services(asset) -> None:
        store["asset"] = asset

    actions.init_session_services = _init_session_services
    actions.restore_coin_context = AsyncMock()
    actions.send_coin_state_replay = AsyncMock(return_value=4)
    actions.send_request_state = AsyncMock()
    actions.send_setup_state = AsyncMock()
    actions.send_flow_state = AsyncMock()
    actions.send_pipeline_summary = AsyncMock()
    actions.send_profile_state = AsyncMock()
    actions.send_credits_state = AsyncMock()
    actions.send_asset_state = AsyncMock()
    actions.save_coin_context = AsyncMock()

    action = MagicMock()
    action.payload = {"value": "BTC"}

    asyncio.run(actions.on_set_asset_context(action))

    actions.send_coin_state_replay.assert_awaited_once_with("BTC")
    actions.send_request_state.assert_not_awaited()
    actions.send_setup_state.assert_not_awaited()
    actions.send_flow_state.assert_not_awaited()
    actions.send_pipeline_summary.assert_not_awaited()


def test_multi_coin_context_isolation_for_extended_state(chainlit_mock):
    ss = _load_session_state(chainlit_mock)
    store = chainlit_mock._store

    # Save ETH extended state
    store["positions"] = {"eth-pos": 1}
    store["last_snapshot"] = {"eth": True}
    store["pending_plan"] = {"eth-plan": True}
    store["trade_setups"] = {"eth-setup": {"asset": "ETH", "status": "draft"}}
    store["request_states_by_coin"] = {"ETH": {"requestId": "r-eth", "assetSymbol": "ETH"}}
    store["flow_states_by_coin"] = {"ETH": {"flow": "dashboard", "assetSymbol": "ETH"}}
    store["pipeline_summaries_by_coin"] = {"ETH": [{"runId": "run-eth", "assetSymbol": "ETH"}]}
    store["setup_states_by_coin"] = {"ETH": {"event": "setup_state", "assetSymbol": "ETH"}}
    store["state_events_by_coin"] = {"ETH": [{"event": "process_state", "requestId": "r-eth"}]}
    asyncio.run(ss.save_coin_context("ETH"))

    # Save BTC extended state
    store["positions"] = {"btc-pos": 2}
    store["last_snapshot"] = {"btc": True}
    store["pending_plan"] = {"btc-plan": True}
    store["trade_setups"] = {"btc-setup": {"asset": "BTC", "status": "active"}}
    store["request_states_by_coin"] = {"BTC": {"requestId": "r-btc", "assetSymbol": "BTC"}}
    store["flow_states_by_coin"] = {"BTC": {"flow": "analyze", "assetSymbol": "BTC"}}
    store["pipeline_summaries_by_coin"] = {"BTC": [{"runId": "run-btc", "assetSymbol": "BTC"}]}
    store["setup_states_by_coin"] = {"BTC": {"event": "setup_state", "assetSymbol": "BTC"}}
    store["state_events_by_coin"] = {"BTC": [{"event": "process_state", "requestId": "r-btc"}]}
    asyncio.run(ss.save_coin_context("BTC"))

    asyncio.run(ss.restore_coin_context("ETH"))
    assert store["positions"] == {"eth-pos": 1}
    assert store["request_state"]["requestId"] == "r-eth"
    assert store["flow_state"]["flow"] == "dashboard"
    assert store["pipeline_summary"]["runId"] == "run-eth"
    assert store["setup_states_by_coin"]["ETH"]["assetSymbol"] == "ETH"
    assert store["state_events_by_coin"]["ETH"][0]["requestId"] == "r-eth"

    asyncio.run(ss.restore_coin_context("BTC"))
    assert store["positions"] == {"btc-pos": 2}
    assert store["request_state"]["requestId"] == "r-btc"
    assert store["flow_state"]["flow"] == "analyze"
    assert store["pipeline_summary"]["runId"] == "run-btc"
    assert store["setup_states_by_coin"]["BTC"]["assetSymbol"] == "BTC"
    assert store["state_events_by_coin"]["BTC"][0]["requestId"] == "r-btc"

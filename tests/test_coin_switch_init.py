"""Tests for coin-switch init behavior.

Ensures switching asset context does not create assistant messages and
updates server-side asset context correctly.
"""

from __future__ import annotations

import importlib
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest

if sys.version_info < (3, 11):
    pytest.skip("coin switch init tests require Python 3.11+", allow_module_level=True)

from models.asset import Asset
from models.user_profile import (
    AnalysisConfig,
    RiskConfig,
    RiskProfile,
    TradingStyle,
    UserGoal,
    UserProfile,
    WidgetConfig,
)


@pytest.fixture()
def chainlit_mock():
    store: dict = {}

    cl = MagicMock()
    cl._store = store
    cl.user_session = MagicMock()
    cl.user_session.get = MagicMock(side_effect=lambda key, default=None: store.get(key, default))
    cl.user_session.set = MagicMock(side_effect=lambda key, value: store.__setitem__(key, value))

    def action_callback(_name: str):
        def decorator(fn):
            return fn

        return decorator

    def _decorator(_fn=None):
        def wrap(fn):
            return fn

        if callable(_fn):
            return _fn
        return wrap

    cl.action_callback = action_callback
    cl.on_chat_start = _decorator
    cl.on_chat_end = _decorator
    cl.on_message = _decorator
    cl.set_chat_profiles = _decorator
    cl.ChatProfile = MagicMock
    cl.Message = MagicMock()

    step_mock = MagicMock()
    step_mock.__aenter__ = AsyncMock(return_value=step_mock)
    step_mock.__aexit__ = AsyncMock(return_value=False)
    cl.Step = MagicMock(return_value=step_mock)

    # Keep mock in sys.modules for the test's lifetime
    # (session_adapter/message_bus do lazy imports at call time)
    prev_cl = sys.modules.get("chainlit")
    sys.modules["chainlit"] = cl
    # Clear adapter/bus caches so they pick up the mock
    for mod_name in list(sys.modules):
        if mod_name.startswith("chat."):
            sys.modules.pop(mod_name, None)
    sys.modules.pop("app", None)

    yield cl

    # Cleanup
    for mod_name in list(sys.modules):
        if mod_name.startswith("chat."):
            sys.modules.pop(mod_name, None)
    sys.modules.pop("app", None)
    if prev_cl is not None:
        sys.modules["chainlit"] = prev_cl
    else:
        sys.modules.pop("chainlit", None)


@pytest.fixture()
def sample_profile() -> UserProfile:
    return UserProfile(
        user_id="u-1",
        style=TradingStyle.DAY,
        risk_profile=RiskProfile.BALANCED,
        goals=[UserGoal.OPPORTUNITIES],
        risk_config=RiskConfig(
            risk_per_trade_pct=1.0,
            max_drawdown_pct=5.0,
            max_daily_trades=8,
            stop_loss_type="atr",
            trailing_stop=True,
            max_position_size_pct=12.0,
        ),
        analysis_config=AnalysisConfig(
            default_timeframes=["1h"],
            analysis_depth="standard",
            signal_strictness="standard",
            data_priority=["technical"],
        ),
        widget_config=WidgetConfig(),
    )


@pytest.mark.asyncio
async def test_coin_switch_does_not_emit_assistant_message_and_updates_asset(
    chainlit_mock,
    sample_profile,
):
    sys.modules.pop("chat.actions", None)
    with pytest.MonkeyPatch.context() as mp:
        mp.setitem(sys.modules, "chainlit", chainlit_mock)
        actions = importlib.import_module("chat.actions")

    store = chainlit_mock._store
    eth = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")
    btc = Asset(symbol="BTC", name="Bitcoin", chain="bitcoin", pair="BTC/USDT")
    store["asset"] = eth
    store["profile"] = sample_profile

    actions.KNOWN_ASSETS = {"ETH": eth, "BTC": btc}
    actions.save_coin_context = AsyncMock()
    actions.restore_coin_context = AsyncMock()
    actions.send_coin_state_replay = AsyncMock(return_value=0)
    actions.send_full_hydration = AsyncMock(return_value=0)
    actions.send_credits_state = AsyncMock()
    actions.send_asset_state = AsyncMock()

    def _init_session_services(asset: Asset) -> None:
        store["asset"] = asset

    actions.init_session_services = _init_session_services

    action = MagicMock()
    action.payload = {"value": "BTC"}

    await actions.on_set_asset_context(action)

    assert store["asset"].symbol == "BTC"
    actions.save_coin_context.assert_awaited_once_with("ETH")
    actions.restore_coin_context.assert_awaited_once_with("BTC")
    actions.send_full_hydration.assert_awaited_once_with("BTC")
    actions.send_asset_state.assert_awaited_once()
    assert chainlit_mock.Message.call_count == 0


@pytest.mark.asyncio
async def test_on_chat_start_uses_selected_asset_and_no_welcome_message(
    chainlit_mock,
    sample_profile,
):
    sys.modules.pop("app", None)
    sys.modules.pop("chat.actions", None)

    with pytest.MonkeyPatch.context() as mp:
        mp.setitem(sys.modules, "chainlit", chainlit_mock)
        app = importlib.import_module("app")

    store = chainlit_mock._store
    eth = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")
    bnb = Asset(symbol="BNB", name="BNB", chain="bsc", pair="BNB/USDT")

    app.KNOWN_ASSETS = {"ETH": eth, "BNB": bnb}
    store["user_env"] = {"selected_asset": "BNB", "switching_coin": "true"}
    store["chat_profile"] = "ETH"

    app.init_session_services = MagicMock(side_effect=lambda a: store.__setitem__("asset", a))
    app.restore_coin_context = AsyncMock()
    app.get_global_profile = AsyncMock(return_value=sample_profile)
    app.update_profile = AsyncMock()
    app.send_asset_state = AsyncMock()
    app.send_credits_state = AsyncMock()
    app.init_agent = MagicMock()

    await app.on_chat_start()

    assert store["asset"].symbol == "BNB"
    app.restore_coin_context.assert_awaited_once_with("BNB")
    app.send_asset_state.assert_awaited_once()
    app.send_credits_state.assert_awaited_once()
    assert chainlit_mock.Message.call_count == 0

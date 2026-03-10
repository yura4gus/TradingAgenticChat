"""Route-level tests for app._route_command behavior."""

from __future__ import annotations

import asyncio
import importlib
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest

if sys.version_info < (3, 11):
    pytest.skip("app routing tests require Python 3.11+", allow_module_level=True)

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

    def _decorator(_fn=None):
        def wrap(fn):
            return fn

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


@pytest.fixture()
def sample_profile() -> UserProfile:
    return UserProfile(
        user_id="u-routing",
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


def _load_app(chainlit_mock):
    sys.modules.pop("app", None)
    sys.modules.pop("chat.actions", None)
    sys.modules.pop("chat.setup_manager", None)
    # Keep chainlit mock in sys.modules so lazy imports resolve at call time
    sys.modules["chainlit"] = chainlit_mock
    return importlib.import_module("app")


def test_route_unknown_uses_context_hint_not_help(chainlit_mock, sample_profile):
    app = _load_app(chainlit_mock)
    asset = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")

    app._send_help_message = AsyncMock()
    app.handle_natural_language = AsyncMock()

    asyncio.run(app._route_command("hm maybe later", sample_profile, asset, request_id="test-req"))

    app.handle_natural_language.assert_awaited_once()
    call_args = app.handle_natural_language.call_args
    assert call_args[0][0] == "hm maybe later"
    assert call_args[0][1] == asset
    assert call_args[0][2] == sample_profile
    app._send_help_message.assert_not_awaited()


def test_route_help_intent_short_circuit(chainlit_mock, sample_profile):
    app = _load_app(chainlit_mock)
    asset = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")

    app._send_help_message = AsyncMock()
    app.handle_natural_language = AsyncMock()

    asyncio.run(app._route_command("what can you do", sample_profile, asset, request_id="test-req"))

    app._send_help_message.assert_awaited_once()
    app.handle_natural_language.assert_not_awaited()


def test_route_context_cancel_in_setup_flow(chainlit_mock, sample_profile):
    app = _load_app(chainlit_mock)
    asset = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")

    chainlit_mock._store["flow_state"] = {"flow": "setup_flow"}
    chainlit_mock._store["trade_setups"] = {
        "setup-1": {"status": "active", "executionStatus": "running", "asset": "ETH"}
    }

    # Mock the storage backend to avoid actual persistence
    import chat.session_state as ss
    ss._backend = MagicMock()
    ss._backend.save_coin_context = AsyncMock()
    ss._backend.restore_coin_context = AsyncMock(return_value={})

    asyncio.run(app._route_command("cancel", sample_profile, asset, request_id="test-req"))

    setups = chainlit_mock._store["trade_setups"]
    assert setups["setup-1"]["status"] == "cancelled"
    assert setups["setup-1"]["executionStatus"] == "cancelled"
    # Verify _setup_version was bumped (SetupManager always bumps)
    assert setups["setup-1"].get("_setup_version", 0) >= 1

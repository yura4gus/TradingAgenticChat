"""Smoke tests — verify that modules import cleanly after refactoring.

Tests requiring Chainlit are skipped if the package is not installed
(CI can install it separately).
"""

import importlib

import pytest

# Modules that do NOT depend on Chainlit
_PURE_MODULES = [
    "models.asset",
    "models.user_profile",
    "models.position",
    "models.trade_plan",
    "models.widgets",
    "credits.manager",
    "templates.registry",
    "agents.base",
    "agents.factory",
    "mock.scenarios",
]

# Modules that REQUIRE Chainlit
_CHAINLIT_MODULES = [
    "chat.session_state",
    "chat.handlers",
    "chat.actions",
]

chainlit_available = importlib.util.find_spec("chainlit") is not None


@pytest.mark.parametrize("module_path", _PURE_MODULES)
def test_pure_module_imports(module_path):
    """All pure-Python modules import without error."""
    importlib.import_module(module_path)


@pytest.mark.parametrize("module_path", _CHAINLIT_MODULES)
@pytest.mark.skipif(not chainlit_available, reason="chainlit not installed")
def test_chat_module_imports(module_path):
    """Chat modules import when Chainlit is available."""
    importlib.import_module(module_path)


def test_known_assets_via_models():
    """Asset model is constructable."""
    from models.asset import Asset

    eth = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")
    assert eth.symbol == "ETH"
    assert eth.pair == "ETH/USDT"


def test_template_registry_has_templates():
    """TemplateRegistry loads built-in templates."""
    from templates.registry import TemplateRegistry

    reg = TemplateRegistry()
    assert len(reg.templates) > 0


def test_credit_manager_initial_state():
    """CreditManager can be instantiated and check affordability."""
    from credits.manager import CreditManager
    from models.user_profile import (
        AnalysisConfig,
        RiskConfig,
        RiskProfile,
        TradingStyle,
        UserGoal,
        UserProfile,
        WidgetConfig,
    )

    cm = CreditManager()
    profile = UserProfile(
        user_id="test",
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
    assert cm.can_afford(profile, "analyze")


@pytest.mark.skipif(not chainlit_available, reason="chainlit not installed")
def test_template_handlers_registered():
    """Template handler map includes key expected entries."""
    from chat.handlers import TEMPLATE_HANDLERS

    expected = {
        "sentiment",
        "whale_tracker",
        "token_safety",
        "daily_alpha",
        "narrative",
        "portfolio_analysis",
        "rebalance",
        "btc_analysis",
        "trade_ideas",
        "compare",
    }
    assert expected.issubset(set(TEMPLATE_HANDLERS.keys()))


@pytest.mark.skipif(not chainlit_available, reason="chainlit not installed")
def test_singletons_created():
    """Singletons are instantiated at import time."""
    from chat.session_state import credit_manager, mcp, rate_limiter, template_registry

    assert credit_manager is not None
    assert mcp is not None
    assert template_registry is not None
    assert rate_limiter is not None

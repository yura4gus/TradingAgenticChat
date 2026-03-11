"""Smoke tests — verify that modules import cleanly after refactoring."""

import importlib

import pytest

_ALL_MODULES = [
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
    "runtime.session.state",
    "chat.handlers",
    "chat.actions",
]


@pytest.mark.parametrize("module_path", _ALL_MODULES)
def test_module_imports(module_path):
    """All modules import without error."""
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


def test_singletons_created():
    """Singletons are instantiated at import time."""
    from runtime.session.state import credit_manager, mcp, rate_limiter, template_registry

    assert credit_manager is not None
    assert mcp is not None
    assert template_registry is not None
    assert rate_limiter is not None

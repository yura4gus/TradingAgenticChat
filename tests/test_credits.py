"""Tests for the credit economy and monetization system."""

import sys

import pytest

if sys.version_info < (3, 11):
    pytest.skip("credit tests require Python 3.11+", allow_module_level=True)

from credits.manager import CreditCost, CreditManager
from models.user_profile import (
    AnalysisConfig,
    RiskConfig,
    RiskProfile,
    SubscriptionTier,
    TradingStyle,
    UserGoal,
    UserProfile,
    WidgetConfig,
)


def _make_profile(
    credits: int = 10,
    tier: SubscriptionTier = SubscriptionTier.FREE,
    deposit: float = 0,
) -> UserProfile:
    return UserProfile(
        user_id="test",
        style=TradingStyle.DAY,
        risk_profile=RiskProfile.BALANCED,
        goals=[UserGoal.OPPORTUNITIES],
        credits_balance=credits,
        subscription_tier=tier,
        deposit_amount_usd=deposit,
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


def test_basic_task_costs():
    cm = CreditManager()
    assert cm.get_task_cost("MARKET_MOOD") == CreditCost.BASIC
    assert cm.get_task_cost("SETUP") == CreditCost.STANDARD_LOW
    assert cm.get_task_cost("BTC_ANALYSIS") == CreditCost.ADVANCED
    assert cm.get_task_cost("TOKEN_REPORT") == CreditCost.PREMIUM
    assert cm.get_task_cost("NEWS") == CreditCost.FREE


def test_free_user_can_afford_basic():
    cm = CreditManager()
    profile = _make_profile(credits=10)
    assert cm.can_afford(profile, "MARKET_MOOD") is True


def test_free_user_cannot_afford_when_exhausted():
    cm = CreditManager()
    profile = _make_profile(credits=0)
    assert cm.can_afford(profile, "MARKET_MOOD") is False


def test_pro_user_unlimited_basic_standard():
    cm = CreditManager()
    profile = _make_profile(credits=0, tier=SubscriptionTier.PRO)
    assert cm.can_afford(profile, "MARKET_MOOD") is True
    assert cm.can_afford(profile, "SETUP") is True
    assert cm.can_afford(profile, "BTC_ANALYSIS") is True
    # Pro cannot access premium
    assert cm.can_afford(profile, "TOKEN_REPORT") is False


def test_elite_user_unlimited_all():
    cm = CreditManager()
    profile = _make_profile(credits=0, tier=SubscriptionTier.ELITE)
    assert cm.can_afford(profile, "MARKET_MOOD") is True
    assert cm.can_afford(profile, "TOKEN_REPORT") is True


def test_spend_deducts_credits():
    cm = CreditManager()
    profile = _make_profile(credits=10)
    updated = cm.spend(profile, "MARKET_MOOD")
    assert updated.credits_balance == 9


def test_spend_does_not_deduct_for_subscribers():
    cm = CreditManager()
    profile = _make_profile(credits=0, tier=SubscriptionTier.PRO)
    updated = cm.spend(profile, "MARKET_MOOD")
    assert updated.credits_balance == 0  # no change


def test_requires_deposit():
    cm = CreditManager()
    no_deposit = _make_profile(deposit=0)
    with_deposit = _make_profile(deposit=100)

    assert cm.requires_deposit(no_deposit, "confirm_execute") is True
    assert cm.requires_deposit(with_deposit, "confirm_execute") is False


def test_daily_limit():
    cm = CreditManager()
    free_no_deposit = _make_profile(deposit=0)
    free_deposited = _make_profile(deposit=200)
    pro = _make_profile(tier=SubscriptionTier.PRO)

    assert cm.get_daily_limit(free_no_deposit) == 1000
    assert cm.get_daily_limit(free_deposited) == 50
    assert cm.get_daily_limit(pro) == -1  # unlimited


def test_render_prompts():
    cm = CreditManager()
    profile = _make_profile(credits=5)

    exhausted = cm.render_exhausted_prompt(profile)
    assert "Credits Exhausted" in exhausted
    assert "Pro" in exhausted

    deposit = cm.render_deposit_prompt()
    assert "Deposit" in deposit

    first_value = cm.render_first_value_prompt(profile)
    assert "credits" in first_value

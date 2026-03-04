"""Tests for the trading_chat library package."""

import pytest

from trading_chat import TradingChatClient, TradingChatConfig
from trading_chat.types import (
    RiskProfile,
    TradePlan,
    TradingStyle,
    UserGoal,
    UserProfile,
)


def test_config_defaults():
    config = TradingChatConfig()
    assert config.anthropic_api_key == ""
    assert config.financial_layer_url == ""
    assert "BTC" in config.default_assets
    assert config.debug is False


def test_client_creation():
    client = TradingChatClient()
    assert client._mcp is not None
    assert client._credit_manager is not None
    assert client._template_registry is not None


def test_create_profile():
    client = TradingChatClient()
    profile = client.create_profile(
        user_id="test-user",
        style="day",
        risk="balanced",
        goals=["opportunities", "protect"],
    )
    assert isinstance(profile, UserProfile)
    assert profile.user_id == "test-user"
    assert profile.style == TradingStyle.DAY
    assert profile.risk_profile == RiskProfile.BALANCED
    assert UserGoal.OPPORTUNITIES in profile.goals
    assert UserGoal.PROTECT in profile.goals


def test_create_profile_scalper():
    client = TradingChatClient()
    profile = client.create_profile(style="scalp", risk="aggressive")
    assert profile.style == TradingStyle.SCALP
    assert profile.risk_profile == RiskProfile.AGGRESSIVE
    assert profile.hotkeys is not None  # Scalpers get hotkeys


def test_get_agent_matches_profile():
    client = TradingChatClient()

    from agents.day_trader_agent import DayTraderAgent
    from agents.institutional_agent import InstitutionalAgent
    from agents.scalper_agent import ScalperAgent
    from agents.swing_agent import SwingAgent

    scalp_profile = client.create_profile(style="scalp", risk="balanced")
    assert isinstance(client.get_agent(scalp_profile), ScalperAgent)

    day_profile = client.create_profile(style="day", risk="balanced")
    assert isinstance(client.get_agent(day_profile), DayTraderAgent)

    swing_profile = client.create_profile(style="swing", risk="balanced")
    assert isinstance(client.get_agent(swing_profile), SwingAgent)

    long_profile = client.create_profile(style="long", risk="balanced")
    assert isinstance(client.get_agent(long_profile), InstitutionalAgent)


def test_match_template():
    client = TradingChatClient()

    template, params = client.match_template("what's the sentiment on BTC")
    assert template is not None
    assert template.name == "sentiment"

    template, _ = client.match_template("hello how are you")
    assert template is None


@pytest.mark.asyncio
async def test_build_snapshot():
    client = TradingChatClient()
    profile = client.create_profile(style="day", risk="balanced")
    snapshot = await client.build_snapshot("ETH", profile)
    assert snapshot.asset == "ETH"
    assert snapshot.technical is not None


@pytest.mark.asyncio
async def test_get_dashboard():
    client = TradingChatClient()
    dashboard = await client.get_dashboard("BTC")
    assert "QUICK_STATS" in dashboard
    assert "FLOW_PRESSURE" in dashboard
    assert "MARKET_MOOD" in dashboard
    assert "LEVELS" in dashboard
    assert "INDICATORS" in dashboard


@pytest.mark.asyncio
async def test_get_widget():
    client = TradingChatClient()
    card = await client.get_widget("MARKET_MOOD", "ETH")
    assert card.asset == "ETH"
    assert card.card_type == "MARKET_MOOD"


@pytest.mark.asyncio
async def test_generate_plan():
    client = TradingChatClient()
    profile = client.create_profile(style="day", risk="balanced")
    plan = await client.generate_plan("ETH", profile)
    assert isinstance(plan, TradePlan)
    assert plan.asset == "ETH"
    assert len(plan.entries) > 0
    assert len(plan.take_profits) == 3


@pytest.mark.asyncio
async def test_full_flow():
    """Test the V7.0 core flow: profile -> dashboard -> plan -> execute."""
    client = TradingChatClient()

    # 1. Create profile
    profile = client.create_profile(style="swing", risk="balanced")
    assert profile.style == TradingStyle.SWING

    # 2. Get dashboard
    dashboard = await client.get_dashboard("ETH")
    assert len(dashboard) >= 5

    # 3. Generate plan
    plan = await client.generate_plan("ETH", profile)
    assert plan.asset == "ETH"
    assert len(plan.entries) == 2  # Swing uses staged entries

    # 4. Execute
    position = await client.execute_plan(plan)
    assert position.asset == "ETH"
    assert position.plan_id == plan.plan_id

    # 5. Evaluate position
    snapshot = await client.build_snapshot("ETH", profile)
    updated = client.evaluate_position(position, snapshot, profile)
    assert updated.position_id == position.position_id

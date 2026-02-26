"""Smart Chat Onboarding — Chainlit interactive flow.

Collects 3 inputs via action buttons:
  1. Goal (trading / investing / hedging / research)
  2. Style (scalp / day / swing / long)
  3. Risk profile (conservative / moderate / aggressive)

Then auto-generates a full working config and displays it as a widget.
"""

from __future__ import annotations

import uuid

import chainlit as cl

from models.user_profile import (
    RiskProfile,
    TradingGoal,
    TradingStyle,
    UserProfile,
)
from onboarding.auto_config import build_auto_config
from widgets.onboarding_widget import render_onboarding_summary


async def run_onboarding() -> UserProfile:
    """Run the full onboarding flow and return a configured UserProfile."""

    # --- Step 1: Goal ---
    goal_response = await cl.AskActionMessage(
        content="**Welcome to RateXAI Trading Chat**\n\nWhat is your primary goal?",
        actions=[
            cl.Action(name="goal", label="Trading", value="trading",
                      description="Active trading for profit"),
            cl.Action(name="goal", label="Investing", value="investing",
                      description="Long-term portfolio growth"),
            cl.Action(name="goal", label="Hedging", value="hedging",
                      description="Risk reduction for existing positions"),
            cl.Action(name="goal", label="Research", value="research",
                      description="Market analysis without execution"),
        ],
    ).send()

    if not goal_response:
        goal_response = cl.Action(name="goal", value="trading")

    goal = TradingGoal(goal_response.get("value", "trading"))
    await cl.Message(content=f"Goal: **{goal.value.title()}**").send()

    # --- Step 2: Style ---
    style_response = await cl.AskActionMessage(
        content="What is your trading style?",
        actions=[
            cl.Action(name="style", label="Scalp", value="scalp",
                      description="Seconds to minutes, high frequency"),
            cl.Action(name="style", label="Day Trading", value="day",
                      description="Intraday, positions closed by end of day"),
            cl.Action(name="style", label="Swing", value="swing",
                      description="Days to weeks, trend following"),
            cl.Action(name="style", label="Long-term", value="long",
                      description="Weeks to months, macro-driven"),
        ],
    ).send()

    if not style_response:
        style_response = cl.Action(name="style", value="day")

    style = TradingStyle(style_response.get("value", "day"))
    await cl.Message(content=f"Style: **{style.value.title()}**").send()

    # --- Step 3: Risk profile ---
    risk_response = await cl.AskActionMessage(
        content="What is your risk tolerance?",
        actions=[
            cl.Action(name="risk", label="Conservative", value="conservative",
                      description="Capital preservation first, smaller positions"),
            cl.Action(name="risk", label="Moderate", value="moderate",
                      description="Balanced risk/reward, standard sizing"),
            cl.Action(name="risk", label="Aggressive", value="aggressive",
                      description="Higher risk for higher returns, larger positions"),
        ],
    ).send()

    if not risk_response:
        risk_response = cl.Action(name="risk", value="moderate")

    risk_profile = RiskProfile(risk_response.get("value", "moderate"))
    await cl.Message(content=f"Risk profile: **{risk_profile.value.title()}**").send()

    # --- Auto-config ---
    risk_config, analysis_config, widget_config = build_auto_config(goal, style, risk_profile)

    profile = UserProfile(
        user_id=str(uuid.uuid4()),
        goal=goal,
        style=style,
        risk_profile=risk_profile,
        risk_config=risk_config,
        analysis_config=analysis_config,
        widget_config=widget_config,
    )

    # Display the generated config as a widget
    summary = render_onboarding_summary(profile)
    await cl.Message(content=summary).send()

    return profile

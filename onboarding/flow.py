"""Smart Chat Onboarding — 5-screen Chainlit interactive flow.

Screen 1: Hook (value prop)
Screen 2: Risk profile (conservative / balanced / aggressive)
Screen 3: Trading style (intraday / swing / position)
Screen 4: Goals (multi-select)
Screen 5: Risk management defaults (sliders)

Then auto-generates a full working config and displays the summary widget.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import chainlit as cl

from models.user_profile import (
    ExperienceLevel,
    RiskProfile,
    TradingGoal,
    TradingStyle,
    UserGoal,
    UserProfile,
)
from onboarding.auto_config import build_auto_config, build_hotkeys, build_rm_defaults
from widgets.html import render_profile_update_html


def create_default_profile() -> UserProfile:
    """Create a sensible default profile without any interactive steps.

    Used for instant start — user can customize later via "reset profile".
    Defaults: Balanced risk, Intraday style, Opportunities + Protect goals.
    """
    style = TradingStyle.INTRADAY
    risk_profile = RiskProfile.BALANCED
    goals = [UserGoal.OPPORTUNITIES, UserGoal.PROTECT]

    rm_defaults = build_rm_defaults(style, risk_profile)
    risk_config, analysis_config, widget_config = build_auto_config(
        TradingGoal.TRADING, style, risk_profile
    )
    hotkeys = build_hotkeys(style)

    return UserProfile(
        user_id=str(uuid.uuid4()),
        created_at=datetime.now(timezone.utc).isoformat(),
        risk_profile=risk_profile,
        style=style,
        goals=goals,
        experience_level=ExperienceLevel.INTERMEDIATE,
        rm_defaults=rm_defaults,
        risk_config=risk_config,
        analysis_config=analysis_config,
        widget_config=widget_config,
        hotkeys=hotkeys,
    )


async def run_onboarding() -> UserProfile:
    """Run the full 5-screen onboarding flow and return a configured UserProfile."""

    # --- Screen 1: Hook ---
    await cl.Message(
        content=(
            "## RateXAI Terminal\n\n"
            "**Noise costs money. We cut through it.**\n\n"
            "Your edge:\n"
            "- Real-time whale tracking\n"
            "- AI sentiment (not just bullish/bearish)\n"
            "- One-click trade execution\n"
        ),
    ).send()

    await cl.AskActionMessage(
        content="Ready to set up your trading profile?",
        actions=[
            cl.Action(name="start", label="Get Started", payload={"value": "start"}),
        ],
    ).send()

    # --- Screen 2: Risk Profile (1/4) ---
    risk_response = await cl.AskActionMessage(
        content="**Step 1/4 — What's your risk appetite?**",
        actions=[
            cl.Action(
                name="risk",
                label="Conservative",
                payload={"value": "conservative"},
                tooltip="Protect capital first. Typical SL: 3-5%",
            ),
            cl.Action(
                name="risk",
                label="Balanced",
                payload={"value": "balanced"},
                tooltip="Risk-adjusted returns. Typical SL: 5-10%",
            ),
            cl.Action(
                name="risk",
                label="Aggressive",
                payload={"value": "aggressive"},
                tooltip="High risk, high reward. Typical SL: 10-20%",
            ),
        ],
    ).send()

    try:
        risk_profile = RiskProfile(
            risk_response.get("payload", {}).get("value", "balanced")
            if risk_response
            else "balanced"
        )
    except ValueError:
        risk_profile = RiskProfile.BALANCED
    await cl.Message(content=f"Risk: **{risk_profile.value.title()}**").send()

    # --- Screen 3: Trading Style (2/4) ---
    style_response = await cl.AskActionMessage(
        content="**Step 2/4 — How do you trade?**",
        actions=[
            cl.Action(
                name="style",
                label="Intraday",
                payload={"value": "intraday"},
                tooltip="Trades last less than 24 hours",
            ),
            cl.Action(
                name="style",
                label="Swing",
                payload={"value": "swing"},
                tooltip="Days to weeks, trend following",
            ),
            cl.Action(
                name="style",
                label="Position",
                payload={"value": "position"},
                tooltip="Weeks to months, macro-driven",
            ),
        ],
    ).send()

    try:
        style = TradingStyle(
            style_response.get("payload", {}).get("value", "intraday")
            if style_response
            else "intraday"
        )
    except ValueError:
        style = TradingStyle.INTRADAY
    await cl.Message(content=f"Style: **{style.value.title()}**").send()

    # --- Screen 4: Goals — multi-select (3/4) ---
    # Chainlit AskActionMessage doesn't natively support multi-select,
    # so we present each goal as a toggle action in sequence.
    goals_response = await cl.AskActionMessage(
        content=("**Step 3/4 — What are you looking for?**\nSelect your primary goal:"),
        actions=[
            cl.Action(
                name="goals",
                label="Protect capital",
                payload={"value": "protect"},
                tooltip="Risk management and capital preservation",
            ),
            cl.Action(
                name="goals",
                label="Find opportunities",
                payload={"value": "opportunities"},
                tooltip="Discover trade setups and signals",
            ),
            cl.Action(
                name="goals",
                label="Execute trades fast",
                payload={"value": "execute"},
                tooltip="Quick order placement and management",
            ),
            cl.Action(
                name="goals",
                label="Track narratives",
                payload={"value": "narratives"},
                tooltip="Follow market themes and trends",
            ),
        ],
    ).send()

    try:
        primary_goal = UserGoal(
            goals_response.get("payload", {}).get("value", "opportunities")
            if goals_response
            else "opportunities"
        )
    except ValueError:
        primary_goal = UserGoal.OPPORTUNITIES
    # Set the primary goal + a sensible companion
    goals = [primary_goal]
    if primary_goal != UserGoal.PROTECT:
        goals.append(UserGoal.PROTECT)  # always include protect

    await cl.Message(content=f"Goals: **{', '.join(g.value.title() for g in goals)}**").send()

    # --- Screen 5: Risk Management Defaults (4/4) ---
    # Generate recommended defaults based on style + risk
    rm_defaults = build_rm_defaults(style, risk_profile)

    await cl.Message(
        content=(
            f"**Step 4/4 — Your recommended trading defaults**\n"
            f"*(auto-configured for {style.value} / {risk_profile.value})*\n\n"
            f"| Parameter | Default |\n"
            f"|---|---|\n"
            f"| Position size | {rm_defaults.position_size_pct}% of deposit |\n"
            f"| Default stop-loss | {rm_defaults.default_sl_pct}% |\n"
            f"| Default take-profit | {rm_defaults.default_tp_pct}% |\n"
            f"| Max slippage | {rm_defaults.max_slippage_pct}% |\n"
            f"| Auto-close unfilled | {rm_defaults.max_order_wait_minutes}min |\n"
            f"| Auto-close stale | {rm_defaults.max_position_age_days}d |\n"
        ),
    ).send()

    await cl.AskActionMessage(
        content="Accept these defaults or customize later?",
        actions=[
            cl.Action(
                name="defaults",
                label="Start Trading",
                payload={"value": "accept"},
                tooltip="Use recommended settings",
            ),
            cl.Action(
                name="defaults",
                label="Customize Later",
                payload={"value": "accept"},
                tooltip="You can adjust in settings anytime",
            ),
        ],
    ).send()

    # --- Build profile ---
    profile_goal = _derive_trading_goal(goals)

    risk_config, analysis_config, widget_config = build_auto_config(
        profile_goal, style, risk_profile
    )

    hotkeys = build_hotkeys(style)

    experience = _infer_experience(style, risk_profile)

    profile = UserProfile(
        user_id=str(uuid.uuid4()),
        created_at=datetime.now(timezone.utc).isoformat(),
        risk_profile=risk_profile,
        style=style,
        goals=goals,
        experience_level=experience,
        rm_defaults=rm_defaults,
        risk_config=risk_config,
        analysis_config=analysis_config,
        widget_config=widget_config,
        hotkeys=hotkeys,
    )

    # Display the generated config as a rich HTML widget
    html = render_profile_update_html(profile)
    element = cl.CustomElement(
        name="WidgetCard",
        props={"html": html, "widgetType": "PROFILE_UPDATE", "asset": ""},
        display="inline",
    )
    await cl.Message(content="", elements=[element]).send()

    return profile


def _derive_trading_goal(goals: list[UserGoal]):
    """Map user goals to a TradingGoal for the auto-config engine."""
    from models.user_profile import TradingGoal

    goal_map = {
        UserGoal.EXECUTE: TradingGoal.TRADING,
        UserGoal.OPPORTUNITIES: TradingGoal.TRADING,
        UserGoal.PROTECT: TradingGoal.HEDGING,
        UserGoal.NARRATIVES: TradingGoal.RESEARCH,
        UserGoal.LEARN: TradingGoal.RESEARCH,
    }
    for g in goals:
        if g in goal_map:
            return goal_map[g]
    return TradingGoal.TRADING


def _infer_experience(style: TradingStyle, risk: RiskProfile) -> ExperienceLevel:
    """Infer experience level from style and risk choices."""
    if style in (TradingStyle.SCALP, TradingStyle.INTRADAY) and risk == RiskProfile.AGGRESSIVE:
        return ExperienceLevel.ADVANCED
    if style in (TradingStyle.LONG, TradingStyle.POSITION) and risk == RiskProfile.CONSERVATIVE:
        return ExperienceLevel.BEGINNER
    return ExperienceLevel.INTERMEDIATE

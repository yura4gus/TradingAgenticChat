"""RateXAI Trading Chat — Chainlit Application Bootstrap (V7.0).

Thin entry point: lifecycle hooks, chat profiles, and message routing.
All business logic lives in the ``chat/`` package:
  - chat/session_state.py — globals, save/restore context, profile
  - chat/handlers.py      — _handle_* functions (dashboard, analyze, etc.)
  - chat/actions.py        — @cl.action_callback handlers
"""

from __future__ import annotations

import logging

import chainlit as cl

# Import chat package (registers all @cl.action_callback via side-effect)
import chat.actions  # noqa: F401  — registers action callbacks with Chainlit
from agents.base import BaseAgent
from chat.actions import execute_template
from chat.handlers import (
    check_credits,
    handle_analyze,
    handle_compare,
    handle_dashboard,
    handle_decision_trace,
    handle_global_feed,
    handle_model_info,
    handle_natural_language,
    handle_orders_status,
    handle_risk_warning,
    handle_status,
    handle_trade_ideas,
    handle_trade_plan,
    send_widget,
)
from chat.session_state import (
    KNOWN_ASSETS,
    cleanup_session,
    credit_manager,
    get_global_profile,
    init_agent,
    init_session_services,
    rate_limiter,
    restore_coin_context,
    save_coin_context,
    template_registry,
    update_profile,
)
from logging_config import setup_logging
from models.asset import Asset
from models.user_profile import UserProfile
from onboarding.flow import create_default_profile, run_onboarding
from widgets.html import render_profile_update_html

setup_logging()
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Chat profiles — one per asset (tabs)
# ---------------------------------------------------------------------------


@cl.set_chat_profiles
async def chat_profiles():
    return [
        cl.ChatProfile(
            name=asset.symbol,
            markdown_description=f"{asset.name} ({asset.pair})",
        )
        for asset in KNOWN_ASSETS.values()
    ]


# ---------------------------------------------------------------------------
# Chat start — onboarding + welcome state
# ---------------------------------------------------------------------------


@cl.on_chat_start
async def on_chat_start():
    """Initialize chat session.

    Onboarding runs once and the profile persists across all asset tabs.
    Per-coin state (positions, snapshots, pending plans) is preserved
    when switching between tabs.
    """
    # Save context of the previously active coin (if any)
    prev_asset: Asset | None = cl.user_session.get("asset")
    if prev_asset and prev_asset.symbol in KNOWN_ASSETS:
        save_coin_context(prev_asset.symbol)

    # Determine active asset from chat profile (tab)
    chat_profile = cl.user_session.get("chat_profile")
    asset_symbol = chat_profile if chat_profile in KNOWN_ASSETS else "ETH"
    asset = KNOWN_ASSETS[asset_symbol]

    # Init session services (LLM, agents, financial layer)
    init_session_services(asset)

    # Restore per-coin context (positions, snapshots, pending plans)
    restore_coin_context(asset_symbol)

    # Profile: reuse across all tabs, create default on first load
    profile = get_global_profile()
    first_time = not profile

    if first_time:
        profile = create_default_profile()

    update_profile(profile)

    # Create persona-based agent from profile
    init_agent(profile)

    # Check if this is a tab switch back to a previously visited coin
    user_env = cl.user_session.get("user_env") or {}
    is_resuming = user_env.get("resuming_coin") == "true"

    if not is_resuming:
        # Full welcome state with quick actions
        await _show_welcome(asset, profile)
    # When resuming: frontend has cached conversation — no messages needed.
    # Server-side state (positions, snapshots, agent) is already initialized above.


async def _show_welcome(asset: Asset, profile: UserProfile):
    """Show the welcome chat panel state with quick action cards."""
    credits_status = credit_manager.render_credits_status(profile)
    agent: BaseAgent = cl.user_session.get("trade_agent")
    persona = agent.persona_name if agent else "Agent"
    provider = agent.provider_name if agent else "demo"
    model = agent.model_id if agent else "none"

    await cl.Message(
        content=(
            f"## {asset.name} ({asset.pair})\n\n"
            f"Agent: **{persona}** ({agent.horizon if agent else ''})\n"
            f"Model: **{provider}** ({model})\n"
            f"Credits: {credits_status}"
        ),
        actions=[
            cl.Action(
                name="show_dashboard",
                label="Dashboard",
                payload={"value": asset.symbol},
                tooltip="Auto-widget dashboard for this token",
            ),
            cl.Action(
                name="qa_sentiment",
                label="Market Mood (1cr)",
                payload={"value": "sentiment"},
                tooltip="Current market sentiment",
            ),
            cl.Action(
                name="qa_whale_tracker",
                label="Whale Moves (2cr)",
                payload={"value": "whale_tracker"},
                tooltip="Whale activity and flows",
            ),
            cl.Action(
                name="qa_daily_alpha",
                label="Trade Setup (2cr)",
                payload={"value": "daily_alpha"},
                tooltip="AI-generated trade setups",
            ),
            cl.Action(
                name="qa_btc_analysis",
                label="Full Analysis (5cr)",
                payload={"value": "btc_analysis"},
                tooltip="Comprehensive analysis report",
            ),
            cl.Action(
                name="qa_trade_ideas",
                label="Trade Ideas (1cr)",
                payload={"value": "trade_ideas"},
                tooltip="AI-generated trade ideas",
            ),
            cl.Action(
                name="qa_compare",
                label="Compare (2cr)",
                payload={"value": "compare"},
                tooltip="Side-by-side asset comparison",
            ),
        ],
    ).send()


# ---------------------------------------------------------------------------
# Chat end — cleanup session data
# ---------------------------------------------------------------------------


@cl.on_chat_end
async def on_chat_end():
    """Clean up per-user state when the WebSocket disconnects."""
    try:
        # Save current coin context before cleanup
        asset: Asset | None = cl.user_session.get("asset")
        if asset:
            save_coin_context(asset.symbol)
        cleanup_session()
    except Exception:
        logger.exception("Error during session cleanup")


# ---------------------------------------------------------------------------
# Message handler — command routing
# ---------------------------------------------------------------------------


@cl.on_message
async def on_message(message: cl.Message):
    """Route user messages to the appropriate handler or template."""
    text = message.content.strip()
    text_lower = text.lower()
    profile: UserProfile | None = cl.user_session.get("profile")
    asset: Asset | None = cl.user_session.get("asset")

    if not profile or not asset:
        await cl.Message(content="Session not ready. Please refresh.").send()
        return

    # Rate limiting — prevent spam/abuse of LLM and MCP requests
    user_id = profile.user_id if profile.user_id else "anon"
    if not rate_limiter.is_allowed(user_id):
        await cl.Message(
            content="You're sending messages too fast. Please wait a moment and try again."
        ).send()
        return

    cl.user_session.set("chat_mode", "conversation")

    # --- Command routing ---
    if text_lower in ("dashboard", "dash", "widgets", "overview"):
        await handle_dashboard(asset, profile)
        return

    if text_lower in ("analyze", "analysis", "snapshot", "context"):
        if not await check_credits(profile, "analyze"):
            return
        await handle_analyze(asset, profile)
        profile = credit_manager.spend(profile, "analyze")
        update_profile(profile)
        return

    if text_lower in ("plan", "trade", "trade plan", "setup"):
        if not await check_credits(profile, "trade_plan"):
            return
        await handle_trade_plan(asset, profile)
        profile = credit_manager.spend(profile, "trade_plan")
        update_profile(profile)
        return

    if text_lower in ("status", "position", "positions"):
        await handle_status()
        return

    if text_lower in ("orders", "order status"):
        await handle_orders_status(asset)
        return

    if text_lower in ("settings", "profile", "config"):
        html = render_profile_update_html(profile)
        await send_widget(html, "PROFILE_UPDATE")
        return

    if text_lower in ("reset profile", "re-onboard", "new profile", "reset settings"):
        profile = await run_onboarding()
        update_profile(profile)
        init_agent(profile)
        profile_html = render_profile_update_html(profile)
        await send_widget(profile_html, "PROFILE_UPDATE")
        return

    if text_lower in ("feed", "global", "global feed"):
        await handle_global_feed()
        return

    if text_lower in ("credits", "balance"):
        status = credit_manager.render_credits_status(profile)
        await cl.Message(content=f"**Credits:** {status}").send()
        return

    if text_lower in ("ideas", "trade ideas", "idea"):
        await handle_trade_ideas(asset)
        return

    if text_lower in ("compare", "vs"):
        await handle_compare(asset)
        return

    if text_lower in ("risk", "risk warning", "warnings"):
        await handle_risk_warning(asset)
        return

    if text_lower in ("audit", "trace", "decision"):
        await handle_decision_trace(asset)
        return

    if text_lower in ("model", "llm", "provider"):
        await handle_model_info()
        return

    # --- Template matching ---
    template, params = template_registry.match(text_lower)
    if template:
        if "token" in params:
            token = params["token"].upper()
            if token in KNOWN_ASSETS:
                asset = KNOWN_ASSETS[token]

        await execute_template(template, params, asset, profile)
        return

    # --- Natural language fallback ---
    await handle_natural_language(text_lower, asset, profile)

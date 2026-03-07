"""RateXAI Trading Chat — Chainlit Application Bootstrap (V7.0).

Thin entry point: lifecycle hooks, chat profiles, and message routing.
All business logic lives in the ``chat/`` package:
  - chat/session_state.py — globals, save/restore context, profile
  - chat/handlers.py      — _handle_* functions (dashboard, analyze, etc.)
  - chat/actions.py        — @cl.action_callback handlers
"""

from __future__ import annotations

import os
import signal as _signal
import uuid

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
    send_asset_state,
    send_credits_state,
    send_widget,
)
from chat.session_state import (
    KNOWN_ASSETS,
    cleanup_session,
    credit_manager,
    get_global_profile,
    init_agent,
    init_session_services,
    rate_limit_allowed,
    restore_coin_context,
    save_coin_context,
    shutdown_storage,
    template_registry,
    update_profile,
)
from logging_config import bind_trace_id, get_logger, setup_logging
from models.asset import Asset
from models.user_profile import UserProfile
from onboarding.flow import create_default_profile, run_onboarding
from widgets.html import render_profile_update_html

setup_logging()
logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# CORS — dynamic allow_origins from env var
# ---------------------------------------------------------------------------
# Chainlit reads allow_origins from config.toml at startup.
# In K8s deployments, we override via the CORS_ALLOWED_ORIGINS env var.

_cors_env = os.environ.get("CORS_ALLOWED_ORIGINS", "").strip()
if _cors_env:
    _cors_origins = [o.strip() for o in _cors_env.split(",") if o.strip()]
    try:
        from chainlit.config import config as _cl_config

        _cl_config.project.allow_origins = _cors_origins
        logger.info(
            "CORS origins overridden from env",
            extra={"event": "cors_override", "origins": _cors_origins},
        )
    except Exception:
        logger.warning("Failed to override CORS allow_origins from env var")


# ---------------------------------------------------------------------------
# Graceful shutdown — SIGTERM handling for K8s
# ---------------------------------------------------------------------------

def _handle_shutdown(signum: int, _frame: object) -> None:
    """Handle SIGTERM/SIGINT: close storage backends gracefully."""
    import asyncio

    sig_name = _signal.Signals(signum).name
    logger.info(
        "Shutdown signal received",
        extra={"event": "shutdown_signal", "signal": sig_name},
    )

    try:
        loop = asyncio.get_running_loop()
        loop.create_task(shutdown_storage())
    except RuntimeError:
        # No running event loop — run synchronously
        asyncio.run(shutdown_storage())


_signal.signal(_signal.SIGTERM, _handle_shutdown)
# SIGINT is typically handled by uvicorn, but register as fallback
try:
    _signal.signal(_signal.SIGINT, _handle_shutdown)
except (OSError, ValueError):
    pass  # SIGINT may not be settable in some environments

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
    trace_id = uuid.uuid4().hex[:12]
    bind_trace_id(trace_id)
    cl.user_session.set("trace_id", trace_id)
    logger.info("Session started", extra={"event": "session_start"})

    # Save context of the previously active coin (if any)
    prev_asset: Asset | None = cl.user_session.get("asset")
    if prev_asset and prev_asset.symbol in KNOWN_ASSETS:
        await save_coin_context(prev_asset.symbol)

    # Determine active asset from frontend-selected tab first, then chat profile.
    # Frontend sends selected_asset in userEnv on token switch.
    user_env = cl.user_session.get("user_env") or {}
    selected_asset = user_env.get("selected_asset")
    chat_profile = cl.user_session.get("chat_profile")
    if selected_asset in KNOWN_ASSETS:
        asset_symbol = selected_asset
    elif chat_profile in KNOWN_ASSETS:
        asset_symbol = chat_profile
    else:
        asset_symbol = "ETH"
    asset = KNOWN_ASSETS[asset_symbol]

    # Init session services (LLM, agents, financial layer)
    init_session_services(asset)

    # Restore per-coin context (positions, snapshots, pending plans)
    await restore_coin_context(asset_symbol)

    # Profile: reuse across all tabs, create default on first load
    profile = await get_global_profile()
    first_time = not profile

    if first_time:
        profile = create_default_profile()

    await update_profile(profile)
    await send_asset_state(asset)
    await send_credits_state(profile)

    # Create persona-based agent from profile
    init_agent(profile)

    # Check if this is a tab switch back to a previously visited coin
    is_resuming = user_env.get("resuming_coin") == "true"
    is_switching_coin = user_env.get("switching_coin") == "true"

    if not is_resuming and not is_switching_coin:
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
    trace_id = cl.user_session.get("trace_id") or "-"
    bind_trace_id(trace_id)
    try:
        # Save current coin context before cleanup
        asset: Asset | None = cl.user_session.get("asset")
        if asset:
            await save_coin_context(asset.symbol)
        await cleanup_session()
        logger.info("Session ended", extra={"event": "session_end"})
    except Exception:
        logger.exception("Error during session cleanup")


# ---------------------------------------------------------------------------
# Message handler — command routing
# ---------------------------------------------------------------------------


@cl.on_message
async def on_message(message: cl.Message):
    """Route user messages to the appropriate handler or template."""
    # Restore trace_id for this request (may be on a new async context)
    trace_id = cl.user_session.get("trace_id") or uuid.uuid4().hex[:12]
    bind_trace_id(trace_id)

    text = message.content.strip()
    text_lower = text.lower()
    profile: UserProfile | None = cl.user_session.get("profile")
    asset: Asset | None = cl.user_session.get("asset")

    if not profile or not asset:
        await cl.Message(content="Session not ready. Please refresh.").send()
        return

    # Rate limiting — prevent spam/abuse of LLM and MCP requests
    user_id = profile.user_id if profile.user_id else "anon"
    if not await rate_limit_allowed(user_id):
        await cl.Message(
            content="You're sending messages too fast. Please wait a moment and try again."
        ).send()
        return

    cl.user_session.set("chat_mode", "conversation")
    logger.info(
        "Message received",
        extra={"event": "message_received", "asset": asset.symbol, "user_id": user_id},
    )

    # --- Command routing ---
    if text_lower in ("dashboard", "dash", "widgets", "overview"):
        logger.info("Routed to dashboard", extra={"event": "intent_routed", "intent": "dashboard"})
        await handle_dashboard(asset, profile)
        return

    if text_lower in ("analyze", "analysis", "snapshot", "context"):
        logger.info("Routed to analyze", extra={"event": "intent_routed", "intent": "analyze"})
        if not await check_credits(profile, "analyze"):
            return
        await handle_analyze(asset, profile)
        profile = credit_manager.spend(profile, "analyze")
        logger.info(
            "Credits spent",
            extra={"event": "credit_spent", "task": "analyze", "cost": 5},
        )
        await update_profile(profile)
        await send_credits_state(profile)
        return

    if text_lower in ("plan", "trade", "trade plan", "setup"):
        logger.info(
            "Routed to trade_plan", extra={"event": "intent_routed", "intent": "trade_plan"},
        )
        if not await check_credits(profile, "trade_plan"):
            return
        await handle_trade_plan(asset, profile)
        profile = credit_manager.spend(profile, "trade_plan")
        logger.info(
            "Credits spent",
            extra={"event": "credit_spent", "task": "trade_plan", "cost": 5},
        )
        await update_profile(profile)
        await send_credits_state(profile)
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
        await update_profile(profile)
        await send_credits_state(profile)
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
        logger.info(
            "Template matched",
            extra={
                "event": "template_matched",
                "template": template.name,
                "params": params,
            },
        )
        if "token" in params:
            token = params["token"].upper()
            if token in KNOWN_ASSETS:
                asset = KNOWN_ASSETS[token]

        await execute_template(template, params, asset, profile)
        return

    # --- Natural language fallback ---
    logger.info(
        "Natural language fallback",
        extra={"event": "intent_routed", "intent": "natural_language"},
    )
    await handle_natural_language(text_lower, asset, profile)

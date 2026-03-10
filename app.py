"""RateXAI Trading Chat — Chainlit Application Bootstrap (V7.0).

Thin entry point: lifecycle hooks, chat profiles, and message routing.
All business logic lives in the ``chat/`` package:
  - chat/session_state.py — globals, save/restore context, profile
  - chat/handlers.py      — _handle_* functions (dashboard, analyze, etc.)
  - chat/actions.py        — @cl.action_callback handlers
"""

from __future__ import annotations

import os
import re
import signal as _signal
import uuid

import chainlit as cl

# Import chat package (registers all @cl.action_callback via side-effect)
import chat.actions  # noqa: F401  — registers action callbacks with Chainlit
from chat.actions import execute_template
from chat.billing import record_billing_event, run_billed
from chat.handlers import (
    handle_analyze,
    handle_btc_analysis,
    handle_compare,
    handle_daily_alpha,
    handle_dashboard,
    handle_decision_trace,
    handle_global_feed,
    handle_model_info,
    handle_natural_language,
    handle_orders_status,
    handle_risk_warning,
    handle_sentiment,
    handle_status,
    handle_token_safety,
    handle_trade_ideas,
    handle_trade_plan,
    handle_whale_tracker,
    send_asset_state,
    send_credits_state,
    send_llm_state,
    send_profile_state,
    send_request_state,
    send_setup_state,
    send_widget,
)
from chat.intent_router import (
    is_help_query,
    normalize_text,
    resolve_context_intent,
    resolve_explicit_intent,
)
from chat.runtime_guard import validate_runtime_config
from chat.session_state import (
    DEFAULT_ASSET_SYMBOL,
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
from widgets.html import render_command_catalog_html, render_profile_update_html

setup_logging()
validate_runtime_config()
logger = get_logger(__name__)


def _log_intent_decision(query: str, route: str, handler: str, source: str) -> None:
    logger.info(
        "Intent decision",
        extra={
            "event": "intent_decision",
            "query": normalize_text(query),
            "route": route,
            "handler": handler,
            "source": source,
        },
    )


def _asset_from_text(text: str, fallback: Asset) -> Asset:
    m = re.search(r"\b(btc|eth|sol|bnb|arb)\b", text.lower())
    if not m:
        return fallback
    symbol = m.group(1).upper()
    return KNOWN_ASSETS.get(symbol, fallback)


async def _send_help_message() -> None:
    """Context-aware help — shows commands relevant to the current flow state."""
    asset: Asset | None = cl.user_session.get("asset")
    token = asset.symbol if asset else DEFAULT_ASSET_SYMBOL

    flow_state = cl.user_session.get("flow_state") or {}
    active_flow = str(flow_state.get("flow", "")).lower()
    setups = cl.user_session.get("trade_setups", {}) or {}
    positions = cl.user_session.get("positions", {}) or {}

    # Base commands always shown
    commands = [
        ("Dashboard", "Auto-widget overview for current asset", "Free", "dashboard"),
        ("Market Mood", "Sentiment and momentum pulse", "1 cr", "market mood"),
        ("Show Whales", "Whale flows and notable transactions", "2 cr", "show whales"),
        ("Today's Alpha", "Curated trade setups for today", "2 cr", "today's alpha"),
        ("Analyze", "Comprehensive analysis card", "5 cr", "analyze"),
        ("Snapshot", "Raw full context snapshot", "5 cr", "snapshot"),
        ("Plan", "Generate trade plan with entry/SL/TP", "5 cr", "plan"),
        (
            f"Is {token} Safe?",
            "On-chain safety deep dive and risk flags",
            "3 cr",
            f"is {token} safe",
        ),
        ("Ideas", "AI-generated trade ideas", "1 cr", "ideas"),
        ("Compare", "Token comparison and relative edge", "2 cr", "compare"),
        ("Orders", "Active orders and fill status", "Free", "orders"),
        ("Risk", "Risk warnings and exposure checks", "Free", "risk"),
        ("Audit", "Decision trace and reasoning factors", "Free", "audit"),
        ("Feed", "Global market and on-chain events", "Free", "feed"),
        ("Status", "Open positions and position state", "Free", "status"),
        ("Model", "Current LLM/provider information", "Free", "model"),
        ("Reset Profile", "Re-run onboarding and profile setup", "Free", "reset profile"),
    ]

    # Context-aware hints based on current state
    context_hints: list[str] = []
    if active_flow == "setup_flow":
        has_active = any(s.get("status") in {"draft", "active"} for s in setups.values())
        if has_active:
            context_hints.append("You have an active setup — say **cancel setup** or **confirm**.")
    if active_flow == "execution_flow":
        context_hints.append("Execution in progress — say **cancel** to abort or wait for completion.")
    if positions:
        context_hints.append(f"You have {len(positions)} open position(s) — try **status** or **risk**.")

    html = render_command_catalog_html(
        commands, asset=token, include_styles=True, context_hints=context_hints,
    )
    await send_widget(html, "COMMAND_CATALOG", token)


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
        asset_symbol = DEFAULT_ASSET_SYMBOL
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
    await send_profile_state(profile)
    await send_credits_state(profile)
    await send_setup_state()
    await send_llm_state()

    # Create persona-based agent from profile
    init_agent(profile)

    # Do not auto-send welcome/start messages.
    # Frontend renders an empty placeholder state until the user acts.
    # Server-side state (positions, snapshots, agent) is initialized above.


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

    # Hard guard: help/commands queries must return instantly and never run analysis.
    if is_help_query(text):
        _log_intent_decision(text, "help", "_send_help_message", "on_message_guard")
        request_id = uuid.uuid4().hex[:10]
        await send_request_state(
            "Request accepted",
            progress=20,
            request_kind="help",
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        await _send_help_message()
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind="help",
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        return

    parts = [p.strip() for p in re.split(r"[;|\n]+", text_lower) if p.strip()]
    if len(parts) > 1:
        for part in parts:
            await _route_command(part, profile, asset, request_id=uuid.uuid4().hex[:10])
        return

    await _route_command(text_lower, profile, asset, request_id=uuid.uuid4().hex[:10])


def _route_kind(explicit_intent: str | None, context_intent: str | None) -> str:
    if explicit_intent:
        mapping = {
            "market_mood": "sentiment",
            "daily_alpha": "trade_setup",
            "trade_plan": "trade_setup",
            "settings": "follow_up",
            "reset_profile": "follow_up",
            "credits": "follow_up",
            "help": "follow_up",
        }
        return mapping.get(explicit_intent, explicit_intent)
    if context_intent:
        mapping = {
            "orders_cancel_all": "orders",
            "setup_modify": "modify_setup",
            "setup_cancel": "modify_setup",
            "setup_confirm": "execution",
            "setup_close": "modify_setup",
            "execution_state": "status",
        }
        return mapping.get(context_intent, "follow_up")
    return "follow_up"


async def _route_command(
    text_lower: str,
    profile: UserProfile,
    asset: Asset,
    *,
    request_id: str,
) -> None:
    """Route a single command/intent string to handlers."""
    explicit_intent = resolve_explicit_intent(text_lower)
    flow_state = cl.user_session.get("flow_state") or {}
    context_intent = resolve_context_intent(text_lower, flow_state)
    request_kind = _route_kind(explicit_intent, context_intent)
    request_meta = {
        "__request_id": request_id,
        "__request_kind": request_kind,
        "__asset_symbol": asset.symbol,
    }

    await send_request_state(
        "Request accepted",
        progress=12,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )

    if explicit_intent == "help":
        _log_intent_decision(text_lower, "help", "_send_help_message", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="help",
            source="on_message",
            command=text_lower,
        )
        await _send_help_message()
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        return

    # --- Command routing ---
    if explicit_intent == "dashboard":
        _log_intent_decision(text_lower, "dashboard", "handle_dashboard", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="dashboard",
            source="on_message",
            command=text_lower,
        )
        await handle_dashboard(asset, profile, request_meta)
        return

    if explicit_intent == "analyze":
        _log_intent_decision(text_lower, "analyze", "handle_btc_analysis", "explicit")
        await run_billed(
            profile,
            "analyze",
            source="on_message",
            command=text_lower,
            operation=lambda: handle_btc_analysis(asset, profile, request_meta),
        )
        return

    if explicit_intent == "snapshot":
        _log_intent_decision(text_lower, "snapshot", "handle_analyze", "explicit")
        await run_billed(
            profile,
            "analyze",
            source="on_message",
            command=text_lower,
            operation=lambda: handle_analyze(asset, profile, request_meta),
        )
        return

    if explicit_intent == "trade_plan":
        _log_intent_decision(text_lower, "trade_plan", "handle_trade_plan", "explicit")
        await run_billed(
            profile,
            "trade_plan",
            source="on_message",
            command=text_lower,
            operation=lambda: handle_trade_plan(asset, profile, request_meta),
        )
        return

    if explicit_intent == "status":
        _log_intent_decision(text_lower, "status", "handle_status", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="status",
            source="on_message",
            command=text_lower,
        )
        await handle_status(request_meta)
        return

    if explicit_intent == "orders":
        _log_intent_decision(text_lower, "orders", "handle_orders_status", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="orders",
            source="on_message",
            command=text_lower,
        )
        await handle_orders_status(asset, params=request_meta)
        return

    if explicit_intent == "settings":
        _log_intent_decision(text_lower, "settings", "render_profile_update_html", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="settings",
            source="on_message",
            command=text_lower,
        )
        html = render_profile_update_html(profile)
        await send_widget(html, "PROFILE_UPDATE")
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        return

    if explicit_intent == "reset_profile":
        _log_intent_decision(text_lower, "reset_profile", "run_onboarding", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="reset_profile",
            source="on_message",
            command=text_lower,
        )
        profile = await run_onboarding()
        await update_profile(profile)
        await send_profile_state(profile)
        await send_credits_state(profile)
        init_agent(profile)
        profile_html = render_profile_update_html(profile)
        await send_widget(profile_html, "PROFILE_UPDATE")
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        return

    if explicit_intent == "feed":
        _log_intent_decision(text_lower, "feed", "handle_global_feed", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="feed",
            source="on_message",
            command=text_lower,
        )
        await handle_global_feed(request_meta)
        return

    if explicit_intent == "credits":
        _log_intent_decision(text_lower, "credits", "render_credits_status", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="credits",
            source="on_message",
            command=text_lower,
        )
        status = credit_manager.render_credits_status(profile)
        await cl.Message(content=f"**Credits:** {status}").send()
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        return

    if explicit_intent == "ideas":
        _log_intent_decision(text_lower, "ideas", "handle_trade_ideas", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="ideas",
            source="on_message",
            command=text_lower,
        )
        await handle_trade_ideas(asset, profile, request_meta)
        return

    if explicit_intent == "compare":
        _log_intent_decision(text_lower, "compare", "handle_compare", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="compare",
            source="on_message",
            command=text_lower,
        )
        await handle_compare(asset, profile, request_meta)
        return

    if explicit_intent == "risk":
        _log_intent_decision(text_lower, "risk", "handle_risk_warning", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="risk",
            source="on_message",
            command=text_lower,
        )
        await handle_risk_warning(asset, profile, request_meta)
        return

    if explicit_intent == "audit":
        _log_intent_decision(text_lower, "audit", "handle_decision_trace", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="audit",
            source="on_message",
            command=text_lower,
        )
        await handle_decision_trace(asset, profile, request_meta)
        return

    if explicit_intent == "model":
        _log_intent_decision(text_lower, "model", "handle_model_info", "explicit")
        await record_billing_event(
            profile,
            event_type="free",
            task_type="model",
            source="on_message",
            command=text_lower,
        )
        await handle_model_info(request_meta)
        return

    if explicit_intent == "market_mood":
        _log_intent_decision(text_lower, "market_mood", "handle_sentiment", "explicit")
        await run_billed(
            profile,
            "sentiment",
            source="on_message",
            command=text_lower,
            operation=lambda: handle_sentiment(asset, profile, request_meta),
        )
        return

    if explicit_intent == "whale_tracker":
        _log_intent_decision(text_lower, "whale_tracker", "handle_whale_tracker", "explicit")
        await run_billed(
            profile,
            "WHALE_TRACKER",
            source="on_message",
            command=text_lower,
            operation=lambda: handle_whale_tracker(asset, profile, request_meta),
        )
        return

    if explicit_intent == "daily_alpha":
        _log_intent_decision(text_lower, "daily_alpha", "handle_daily_alpha", "explicit")
        await run_billed(
            profile,
            "SETUP",
            source="on_message",
            command=text_lower,
            operation=lambda: handle_daily_alpha(asset, profile, request_meta),
        )
        return

    if explicit_intent == "token_safety":
        _log_intent_decision(text_lower, "token_safety", "handle_token_safety", "explicit")
        target = _asset_from_text(text_lower, asset)
        token_meta = {**request_meta, "__asset_symbol": target.symbol}
        await run_billed(
            profile,
            "TOKEN_ONCHAIN",
            source="on_message",
            command=text_lower,
            operation=lambda: handle_token_safety(target, profile, token_meta),
        )
        return

    if context_intent == "orders":
        target = _asset_from_text(text_lower, asset)
        request_meta = {**request_meta, "__asset_symbol": target.symbol}
        _log_intent_decision(text_lower, "orders", "handle_orders_status", "context")
        await handle_orders_status(target, params=request_meta)
        return

    if context_intent == "orders_cancel_all":
        target = _asset_from_text(text_lower, asset)
        positions: dict = cl.user_session.get("positions", {}) or {}
        kept = {}
        removed = 0
        for pos_id, pos in positions.items():
            if str(getattr(pos, "asset", "")).upper() == target.symbol:
                removed += 1
                continue
            kept[pos_id] = pos
        cl.user_session.set("positions", kept)
        await save_coin_context(target.symbol)
        await cl.Message(
            content=f"Cancelled tracking for {removed} active order(s) on {target.symbol}."
        ).send()
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=target.symbol,
        )
        return

    if context_intent == "setup_modify":
        target = _asset_from_text(text_lower, asset)
        modify_meta = {**request_meta, "__asset_symbol": target.symbol}
        _log_intent_decision(text_lower, "setup_modify", "handle_decision_trace", "context")
        await handle_decision_trace(target, profile, modify_meta)
        await cl.Message(
            content=(
                "Modify flow detected. Review trace above and use"
                " setup actions (Confirm / Cancel / Close Setup)."
            )
        ).send()
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=target.symbol,
        )
        return

    if context_intent == "setup_cancel":
        from chat.setup_manager import setup_manager

        setups: dict = cl.user_session.get("trade_setups", {}) or {}
        latest_id = next(reversed(setups.keys()), None) if setups else None
        if latest_id:
            cancelled = await setup_manager.cancel_setup(latest_id, source="intent")
            if cancelled:
                await cl.Message(content=f"Setup `{latest_id}` cancelled.").send()
            else:
                await cl.Message(content="Setup already in terminal state.").send()
        else:
            await cl.Message(content="No active setup to cancel.").send()
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        return

    if context_intent == "setup_confirm":
        _log_intent_decision(text_lower, "setup_confirm", "show_setup_actions", "context")
        setups: dict = cl.user_session.get("trade_setups", {}) or {}
        latest_id = next(reversed(setups.keys()), None) if setups else None
        if latest_id:
            await cl.Message(
                content="Ready to execute latest setup.",
                actions=[
                    cl.Action(
                        name="confirm_execute",
                        label="Confirm & Execute",
                        payload={"value": latest_id},
                    ),
                    cl.Action(
                        name="cancel_plan",
                        label="Cancel Setup",
                        payload={"value": latest_id},
                    ),
                ],
            ).send()
        else:
            await cl.Message(content="No setup is awaiting confirmation.").send()
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        return

    if context_intent == "setup_close":
        setups: dict = cl.user_session.get("trade_setups", {}) or {}
        latest_id = next(reversed(setups.keys()), None) if setups else None
        if latest_id:
            await cl.Message(
                content="Close latest setup tracking?",
                actions=[
                    cl.Action(
                        name="close_setup", label="Close Setup", payload={"value": latest_id}
                    ),
                ],
            ).send()
        else:
            await cl.Message(content="No setup to close.").send()
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        return

    if context_intent == "execution_state":
        _log_intent_decision(text_lower, "execution_state", "handle_status", "context")
        await handle_status(request_meta)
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
        _log_intent_decision(text_lower, template.name, "execute_template", "template")
        if "token" in params:
            token = params["token"].upper()
            if token in KNOWN_ASSETS:
                asset = KNOWN_ASSETS[token]

        params = {**params, **request_meta}
        await execute_template(template, params, asset, profile)
        return

    # --- Natural language fallback ---
    _log_intent_decision(text_lower, "natural_language", "handle_natural_language", "fallback")
    await record_billing_event(
        profile,
        event_type="free",
        task_type="fallback",
        source="on_message",
        command=text_lower,
    )
    await handle_natural_language(text_lower, asset, profile, request_meta)

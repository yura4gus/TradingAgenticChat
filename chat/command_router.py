"""Declarative command routing — replaces the 460-line if/elif chain in app.py.

Each ``Route`` describes *how* to dispatch an intent: which handler to call,
how to bill, and how to map the intent name to a ``request_kind``.

Context intents (intents that depend on active flow state, e.g. confirm
setup, cancel order) are handled separately via ``CONTEXT_ROUTES``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from chat.billing import record_billing_event, run_billed
from chat.intent_router import resolve_context_intent, resolve_explicit_intent
from chat.message_bus import bus
from runtime.session.adapter import session
from chat.session_state import (
    KNOWN_ASSETS,
    credit_manager,
    init_agent,
    save_coin_context,
    update_profile,
)
from logging_config import get_logger
from models.asset import Asset
from models.user_profile import UserProfile

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Route definitions
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Route:
    """A single explicit-intent route."""

    handler_name: str  # for logging
    billing_type: str  # "free" or task_type for run_billed
    request_kind: str  # overrides default intent→kind mapping
    is_free: bool = True
    # If True, asset is resolved from text (for token_safety)
    resolve_asset_from_text: bool = False


# Maps explicit intent name → Route
# Handler functions are NOT stored here to avoid circular imports.
# Instead, _resolve_handler() does lazy lookup.
EXPLICIT_ROUTES: dict[str, Route] = {
    "help":          Route("_send_help_message",   "help",          "follow_up"),
    "dashboard":     Route("handle_dashboard",     "dashboard",     "dashboard"),
    "analyze":       Route("handle_btc_analysis",  "analyze",       "analyze",       is_free=False),
    "snapshot":      Route("handle_analyze",       "analyze",       "snapshot",      is_free=False),
    "trade_plan":    Route("handle_trade_plan",    "trade_plan",    "trade_setup",   is_free=False),
    "status":        Route("handle_status",        "status",        "status"),
    "orders":        Route("handle_orders_status", "orders",        "orders"),
    "settings":      Route("handle_settings",      "settings",      "follow_up"),
    "reset_profile": Route("handle_reset_profile", "reset_profile", "follow_up"),
    "feed":          Route("handle_global_feed",   "feed",          "feed"),
    "credits":       Route("handle_credits",       "credits",       "follow_up"),
    "ideas":         Route("handle_trade_ideas",   "ideas",         "ideas",         is_free=False),
    "compare":       Route("handle_compare",       "compare",       "compare",       is_free=False),
    "risk":          Route("handle_risk_warning",  "risk",          "risk"),
    "audit":         Route("handle_decision_trace","audit",         "audit"),
    "model":         Route("handle_model_info",    "model",         "model"),
    "market_mood":   Route("handle_sentiment",     "sentiment",     "sentiment",     is_free=False),
    "whale_tracker": Route("handle_whale_tracker", "WHALE_TRACKER", "whale_tracker", is_free=False),
    "daily_alpha":   Route("handle_daily_alpha",   "SETUP",         "trade_setup",   is_free=False),
    "token_safety":  Route("handle_token_safety",  "TOKEN_ONCHAIN", "token_safety",  is_free=False, resolve_asset_from_text=True),
}


# Maps context intent → request_kind
CONTEXT_KIND_MAP: dict[str, str] = {
    "orders_cancel_all": "orders",
    "setup_modify":      "modify_setup",
    "setup_cancel":      "modify_setup",
    "setup_confirm":     "execution",
    "setup_close":       "modify_setup",
    "execution_state":   "status",
}


def _asset_from_text(text: str, fallback: Asset) -> Asset:
    m = re.search(r"\b(btc|eth|sol|bnb|arb)\b", text.lower())
    if not m:
        return fallback
    symbol = m.group(1).upper()
    return KNOWN_ASSETS.get(symbol, fallback)


def _log_intent_decision(query: str, route: str, handler: str, source: str) -> None:
    from chat.intent_router import normalize_text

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


# ---------------------------------------------------------------------------
# Routing engine
# ---------------------------------------------------------------------------


async def route_command(
    text_lower: str,
    profile: UserProfile,
    asset: Asset,
    *,
    request_id: str,
) -> None:
    """Route a single command/intent string to the appropriate handler.

    Replaces the old ``_route_command()`` in app.py.
    """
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
        send_request_state,
        send_widget,
    )
    from chat.actions import execute_template
    from chat.session_state import template_registry
    from onboarding.flow import run_onboarding
    from widgets.html import render_command_catalog_html, render_profile_update_html

    explicit_intent = resolve_explicit_intent(text_lower)
    flow_state = session.get("flow_state") or {}
    context_intent = resolve_context_intent(text_lower, flow_state)

    # Determine request_kind
    route = EXPLICIT_ROUTES.get(explicit_intent) if explicit_intent else None
    if route:
        request_kind = route.request_kind
    elif context_intent:
        request_kind = CONTEXT_KIND_MAP.get(context_intent, "follow_up")
    else:
        request_kind = "follow_up"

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

    # ----- Explicit intent routing -----
    if explicit_intent and route:
        _log_intent_decision(text_lower, explicit_intent, route.handler_name, "explicit")

        # Resolve target asset for token_safety
        target_asset = asset
        if route.resolve_asset_from_text:
            target_asset = _asset_from_text(text_lower, asset)
            request_meta = {**request_meta, "__asset_symbol": target_asset.symbol}

        # Map intent → handler callable
        handler_map: dict[str, Callable[..., Awaitable[None]]] = {
            "help":          lambda: _dispatch_help(
                asset, send_widget, send_request_state, request_kind, request_id, render_command_catalog_html,
            ),
            "dashboard":     lambda: handle_dashboard(asset, profile, request_meta),
            "analyze":       lambda: handle_btc_analysis(asset, profile, request_meta),
            "snapshot":      lambda: handle_analyze(asset, profile, request_meta),
            "trade_plan":    lambda: handle_trade_plan(asset, profile, request_meta),
            "status":        lambda: handle_status(request_meta),
            "orders":        lambda: handle_orders_status(asset, params=request_meta),
            "settings":      lambda: _dispatch_settings(
                profile, asset, send_widget, send_request_state, request_kind, request_id, render_profile_update_html,
            ),
            "reset_profile": lambda: _dispatch_reset_profile(
                profile, asset, send_widget, send_request_state, request_kind, request_id,
                render_profile_update_html, run_onboarding,
            ),
            "feed":          lambda: handle_global_feed(request_meta),
            "credits":       lambda: _dispatch_credits(
                profile, asset, send_request_state, request_kind, request_id,
            ),
            "ideas":         lambda: handle_trade_ideas(asset, profile, request_meta),
            "compare":       lambda: handle_compare(asset, profile, request_meta),
            "risk":          lambda: handle_risk_warning(asset, profile, request_meta),
            "audit":         lambda: handle_decision_trace(asset, profile, request_meta),
            "model":         lambda: handle_model_info(request_meta),
            "market_mood":   lambda: handle_sentiment(asset, profile, request_meta),
            "whale_tracker": lambda: handle_whale_tracker(asset, profile, request_meta),
            "daily_alpha":   lambda: handle_daily_alpha(asset, profile, request_meta),
            "token_safety":  lambda: handle_token_safety(target_asset, profile, request_meta),
        }

        operation = handler_map.get(explicit_intent)
        if operation is None:
            logger.warning("No handler mapped for explicit intent: %s", explicit_intent)
            return

        if route.is_free:
            await record_billing_event(
                profile,
                event_type="free",
                task_type=route.billing_type,
                source="on_message",
                command=text_lower,
            )
            await operation()
        else:
            await run_billed(
                profile,
                route.billing_type,
                source="on_message",
                command=text_lower,
                operation=operation,
            )
        return

    # ----- Context intent routing -----
    if context_intent:
        await _dispatch_context_intent(
            context_intent,
            text_lower,
            profile,
            asset,
            request_kind=request_kind,
            request_id=request_id,
            request_meta=request_meta,
            handle_orders_status=handle_orders_status,
            handle_decision_trace=handle_decision_trace,
            handle_status=handle_status,
            send_request_state=send_request_state,
        )
        return

    # ----- Template matching -----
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

    # ----- Natural language fallback -----
    _log_intent_decision(text_lower, "natural_language", "handle_natural_language", "fallback")
    await record_billing_event(
        profile,
        event_type="free",
        task_type="fallback",
        source="on_message",
        command=text_lower,
    )
    await handle_natural_language(text_lower, asset, profile, request_meta)


# ---------------------------------------------------------------------------
# Small inline dispatchers for intents that don't have a handler in handlers.py
# ---------------------------------------------------------------------------


async def _dispatch_help(asset, send_widget, send_request_state, request_kind, request_id, render_command_catalog_html):
    """Render the help / command catalog widget."""
    from chat.help import build_catalog_tuples
    from chat.session_state import DEFAULT_ASSET_SYMBOL

    token = asset.symbol if asset else DEFAULT_ASSET_SYMBOL

    flow_state = session.get("flow_state") or {}
    active_flow = str(flow_state.get("flow", "")).lower()
    setups = session.get("trade_setups", {}) or {}
    positions = session.get("positions", {}) or {}

    context_hints: list[str] = []
    if active_flow == "setup_flow":
        has_active = any(s.get("status") in {"draft", "active"} for s in setups.values())
        if has_active:
            context_hints.append("You have an active setup — say **cancel setup** or **confirm**.")
    if active_flow == "execution_flow":
        context_hints.append(
            "Execution in progress — say **cancel** to abort or wait for completion."
        )
    if positions:
        context_hints.append(
            f"You have {len(positions)} open position(s) — try **status** or **risk**."
        )

    commands = build_catalog_tuples(token)
    html = render_command_catalog_html(commands, asset=token, include_styles=True, context_hints=context_hints)
    await send_widget(html, "COMMAND_CATALOG", token)
    await send_request_state(
        "Done",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=token,
    )


async def _dispatch_settings(profile, asset, send_widget, send_request_state, request_kind, request_id, render_profile_update_html):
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


async def _dispatch_reset_profile(profile, asset, send_widget, send_request_state, request_kind, request_id, render_profile_update_html, run_onboarding):
    from chat.handlers import send_credits_state, send_profile_state

    profile = await run_onboarding()
    await update_profile(profile)
    await send_profile_state(profile)
    await send_credits_state(profile)
    init_agent(profile)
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


async def _dispatch_credits(profile, asset, send_request_state, request_kind, request_id):
    status = credit_manager.render_credits_status(profile)
    await bus.send_message(f"**Credits:** {status}")
    await send_request_state(
        "Done",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )


async def _dispatch_context_intent(
    context_intent: str,
    text_lower: str,
    profile: UserProfile,
    asset: Asset,
    *,
    request_kind: str,
    request_id: str,
    request_meta: dict,
    handle_orders_status,
    handle_decision_trace,
    handle_status,
    send_request_state,
) -> None:
    """Handle context-dependent intents (orders, setup confirm/cancel/close, etc.)."""
    target = _asset_from_text(text_lower, asset)

    if context_intent == "orders":
        meta = {**request_meta, "__asset_symbol": target.symbol}
        _log_intent_decision(text_lower, "orders", "handle_orders_status", "context")
        await handle_orders_status(target, params=meta)
        return

    if context_intent == "orders_cancel_all":
        positions: dict = session.get("positions", {}) or {}
        kept = {}
        removed = 0
        for pos_id, pos in positions.items():
            if str(getattr(pos, "asset", "")).upper() == target.symbol:
                removed += 1
                continue
            kept[pos_id] = pos
        session.set("positions", kept)
        await save_coin_context(target.symbol)
        await bus.send_message(
            f"Cancelled tracking for {removed} active order(s) on {target.symbol}."
        )
        await send_request_state(
            "Done", status="done", progress=100,
            request_kind=request_kind, request_id=request_id, asset_symbol=target.symbol,
        )
        return

    if context_intent == "setup_modify":
        modify_meta = {**request_meta, "__asset_symbol": target.symbol}
        _log_intent_decision(text_lower, "setup_modify", "handle_decision_trace", "context")
        await handle_decision_trace(target, profile, modify_meta)
        await bus.send_message(
            "Modify flow detected. Review trace above and use"
            " setup actions (Confirm / Cancel / Close Setup)."
        )
        await send_request_state(
            "Done", status="done", progress=100,
            request_kind=request_kind, request_id=request_id, asset_symbol=target.symbol,
        )
        return

    if context_intent == "setup_cancel":
        from chat.setup_manager import setup_manager

        setups: dict = session.get("trade_setups", {}) or {}
        latest_id = next(reversed(setups.keys()), None) if setups else None
        if latest_id:
            cancelled = await setup_manager.cancel_setup(latest_id, source="intent")
            if cancelled:
                await bus.send_message(f"Setup `{latest_id}` cancelled.")
            else:
                await bus.send_message("Setup already in terminal state.")
        else:
            await bus.send_message("No active setup to cancel.")
        await send_request_state(
            "Done", status="done", progress=100,
            request_kind=request_kind, request_id=request_id, asset_symbol=asset.symbol,
        )
        return

    if context_intent == "setup_confirm":
        _log_intent_decision(text_lower, "setup_confirm", "show_setup_actions", "context")
        setups: dict = session.get("trade_setups", {}) or {}
        latest_id = next(reversed(setups.keys()), None) if setups else None
        if latest_id:
            await bus.ask_action(
                "Ready to execute latest setup.",
                [
                    {"name": "confirm_execute", "label": "Confirm & Execute", "payload": {"value": latest_id}},
                    {"name": "cancel_plan", "label": "Cancel Setup", "payload": {"value": latest_id}},
                ],
            )
        else:
            await bus.send_message("No setup is awaiting confirmation.")
        await send_request_state(
            "Done", status="done", progress=100,
            request_kind=request_kind, request_id=request_id, asset_symbol=asset.symbol,
        )
        return

    if context_intent == "setup_close":
        setups: dict = session.get("trade_setups", {}) or {}
        latest_id = next(reversed(setups.keys()), None) if setups else None
        if latest_id:
            await bus.ask_action(
                "Close latest setup tracking?",
                [{"name": "close_setup", "label": "Close Setup", "payload": {"value": latest_id}}],
            )
        else:
            await bus.send_message("No setup to close.")
        await send_request_state(
            "Done", status="done", progress=100,
            request_kind=request_kind, request_id=request_id, asset_symbol=asset.symbol,
        )
        return

    if context_intent == "execution_state":
        _log_intent_decision(text_lower, "execution_state", "handle_status", "context")
        await handle_status(request_meta)
        return

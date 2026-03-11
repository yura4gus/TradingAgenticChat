"""Declarative command routing — replaces the 460-line if/elif chain in app.py.

Each ``Route`` describes *how* to dispatch an intent: which handler to call,
how to bill, and how to map the intent name to a ``request_kind``.

Context intents (intents that depend on active flow state, e.g. confirm
setup, cancel order) are handled separately via ``CONTEXT_ROUTES``.

Phase 9: Inline dispatchers extracted to ``chat.command_dispatchers``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Awaitable, Callable

from chat.billing import record_billing_event, run_billed
from chat.command_dispatchers import (
    dispatch_context_intent,
    dispatch_credits,
    dispatch_help,
    dispatch_reset_profile,
    dispatch_settings,
)
from chat.intent_router import resolve_context_intent, resolve_explicit_intent
from runtime.session.adapter import session
from runtime.session.state import KNOWN_ASSETS
from logging_config import get_logger
from models.asset import Asset
from models.user_profile import UserProfile

# #3: Handlers that already create their own process_flow internally.
# All other handlers will be wrapped in a process_flow at the router level.
_SELF_MANAGED_FLOW_INTENTS = {
    "dashboard", "analyze", "snapshot", "trade_plan", "status", "orders",
    "feed", "ideas", "compare", "risk", "audit", "model",
    "market_mood", "whale_tracker", "daily_alpha", "token_safety",
}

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
EXPLICIT_ROUTES: dict[str, Route] = {
    "help":          Route("dispatch_help",          "help",          "follow_up"),
    "dashboard":     Route("handle_dashboard",       "dashboard",     "dashboard"),
    "analyze":       Route("handle_btc_analysis",    "analyze",       "analyze",       is_free=False),
    "snapshot":      Route("handle_analyze",         "analyze",       "snapshot",      is_free=False),
    "trade_plan":    Route("handle_trade_plan",      "trade_plan",    "trade_setup",   is_free=False),
    "status":        Route("handle_status",          "status",        "status"),
    "orders":        Route("handle_orders_status",   "orders",        "orders"),
    "settings":      Route("dispatch_settings",      "settings",      "follow_up"),
    "reset_profile": Route("dispatch_reset_profile", "reset_profile", "follow_up"),
    "feed":          Route("handle_global_feed",     "feed",          "feed"),
    "credits":       Route("dispatch_credits",       "credits",       "follow_up"),
    "ideas":         Route("handle_trade_ideas",     "ideas",         "ideas",         is_free=False),
    "compare":       Route("handle_compare",         "compare",       "compare",       is_free=False),
    "risk":          Route("handle_risk_warning",    "risk",          "risk"),
    "audit":         Route("handle_decision_trace",  "audit",         "audit"),
    "model":         Route("handle_model_info",      "model",         "model"),
    "market_mood":   Route("handle_sentiment",       "sentiment",     "sentiment",     is_free=False),
    "whale_tracker": Route("handle_whale_tracker",   "WHALE_TRACKER", "whale_tracker", is_free=False),
    "daily_alpha":   Route("handle_daily_alpha",     "SETUP",         "trade_setup",   is_free=False),
    "token_safety":  Route("handle_token_safety",    "TOKEN_ONCHAIN", "token_safety",  is_free=False, resolve_asset_from_text=True),
    # AST-1: Also enable text-based asset extraction for these handlers
    # so "Analyze ETH" while on BTC tab correctly targets ETH
}

# AST-1: Routes that should resolve asset from user text
_ASSET_EXTRACT_ROUTES = {
    "analyze", "snapshot", "trade_plan", "ideas", "compare",
    "market_mood", "whale_tracker", "daily_alpha", "risk",
    "token_safety",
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
    """Route a single command/intent string to the appropriate handler."""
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
    from runtime.session.state import template_registry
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

    # ----- Explicit intent routing -----
    if explicit_intent and route:
        _log_intent_decision(text_lower, explicit_intent, route.handler_name, "explicit")

        target_asset = asset
        # AST-1: Extract asset from text for all relevant routes
        if route.resolve_asset_from_text or explicit_intent in _ASSET_EXTRACT_ROUTES:
            target_asset = _asset_from_text(text_lower, asset)
            if target_asset.symbol != asset.symbol:
                request_meta = {**request_meta, "__asset_symbol": target_asset.symbol}

        # AST-1: Handlers in _ASSET_EXTRACT_ROUTES use target_asset (text-extracted),
        # others use the session asset.
        handler_map: dict[str, Callable[..., Awaitable[None]]] = {
            "help":          lambda: dispatch_help(
                asset, send_widget, send_request_state, request_kind, request_id, render_command_catalog_html,
            ),
            "dashboard":     lambda: handle_dashboard(asset, profile, request_meta),
            "analyze":       lambda: handle_btc_analysis(target_asset, profile, request_meta),
            "snapshot":      lambda: handle_analyze(target_asset, profile, request_meta),
            "trade_plan":    lambda: handle_trade_plan(target_asset, profile, request_meta),
            "status":        lambda: handle_status(request_meta),
            "orders":        lambda: handle_orders_status(asset, params=request_meta),
            "settings":      lambda: dispatch_settings(
                profile, asset, send_widget, send_request_state, request_kind, request_id, render_profile_update_html,
            ),
            "reset_profile": lambda: dispatch_reset_profile(
                profile, asset, send_widget, send_request_state, request_kind, request_id,
                render_profile_update_html, run_onboarding,
            ),
            "feed":          lambda: handle_global_feed(request_meta),
            "credits":       lambda: dispatch_credits(
                profile, asset, send_request_state, request_kind, request_id,
            ),
            "ideas":         lambda: handle_trade_ideas(target_asset, profile, request_meta),
            "compare":       lambda: handle_compare(target_asset, profile, request_meta),
            "risk":          lambda: handle_risk_warning(target_asset, profile, request_meta),
            "audit":         lambda: handle_decision_trace(asset, profile, request_meta),
            "model":         lambda: handle_model_info(request_meta),
            "market_mood":   lambda: handle_sentiment(target_asset, profile, request_meta),
            "whale_tracker": lambda: handle_whale_tracker(target_asset, profile, request_meta),
            "daily_alpha":   lambda: handle_daily_alpha(target_asset, profile, request_meta),
            "token_safety":  lambda: handle_token_safety(target_asset, profile, request_meta),
        }

        operation = handler_map.get(explicit_intent)
        if operation is None:
            logger.warning("No handler mapped for explicit intent: %s", explicit_intent)
            return

        # #3: Wrap handlers that don't manage their own process_flow
        if explicit_intent not in _SELF_MANAGED_FLOW_INTENTS:
            from activities.process_flow import process_flow as _pf

            _asset_sym = request_meta.get("__asset_symbol", asset.symbol)
            _original_op = operation

            async def _wrapped_op() -> None:
                async with _pf(request_id, request_kind, _asset_sym):
                    await _original_op()

            operation = _wrapped_op

        if route.is_free:
            await record_billing_event(
                profile, event_type="free", task_type=route.billing_type,
                source="on_message", command=text_lower,
            )
            await operation()
        else:
            await run_billed(
                profile, route.billing_type, source="on_message",
                command=text_lower, operation=operation,
            )
        return

    # ----- Context intent routing -----
    if context_intent:
        # #3: Context dispatch handlers that delegate to self-managed handlers
        # (orders, execution_state) are fine. Others (setup_cancel, setup_confirm,
        # orders_cancel_all, setup_close, setup_modify) use send_request_state
        # directly — wrap them with process_flow.
        _ctx_self_managed = {"orders", "execution_state"}
        if context_intent in _ctx_self_managed:
            await dispatch_context_intent(
                context_intent, text_lower, profile, asset,
                request_kind=request_kind, request_id=request_id, request_meta=request_meta,
                asset_from_text=_asset_from_text, log_intent_decision=_log_intent_decision,
                handle_orders_status=handle_orders_status, handle_decision_trace=handle_decision_trace,
                handle_status=handle_status, send_request_state=send_request_state,
            )
        else:
            from activities.process_flow import process_flow as _pf

            async with _pf(request_id, request_kind, asset.symbol):
                await dispatch_context_intent(
                    context_intent, text_lower, profile, asset,
                    request_kind=request_kind, request_id=request_id, request_meta=request_meta,
                    asset_from_text=_asset_from_text, log_intent_decision=_log_intent_decision,
                    handle_orders_status=handle_orders_status, handle_decision_trace=handle_decision_trace,
                    handle_status=handle_status, send_request_state=send_request_state,
                )
        return

    # ----- Template matching -----
    template, params = template_registry.match(text_lower)
    if template:
        logger.info(
            "Template matched",
            extra={"event": "template_matched", "template": template.name, "params": params},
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
        profile, event_type="free", task_type="fallback",
        source="on_message", command=text_lower,
    )
    await handle_natural_language(text_lower, asset, profile, request_meta)

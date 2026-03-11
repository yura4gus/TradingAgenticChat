"""Navigation actions — asset context switching, hot commands, dashboard."""

from __future__ import annotations

import uuid

from chat.action_registry import registry
from chat.actions.helpers import _action_request_meta, _log_action_intent
from chat.actions.template_executor import _execute_template
from chat.billing import run_billed
from chat.handlers import (
    handle_analyze,
    handle_btc_analysis,
    handle_compare,
    handle_dashboard,
    handle_decision_trace,
    handle_global_feed,
    handle_model_info,
    handle_orders_status,
    handle_risk_warning,
    handle_status,
    handle_token_safety,
    handle_trade_ideas,
    handle_trade_plan,
    send_asset_state,
    send_credits_state,
    send_flow_state,
    send_full_hydration,
    send_pipeline_summary,
    send_profile_state,
    send_request_state,
    send_setup_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.session.adapter import session
from runtime.session.state import (
    KNOWN_ASSETS,
    init_session_services,
    restore_coin_context,
    save_coin_context,
    template_registry,
    update_profile,
)
from logging_config import get_logger
from models.asset import Asset
from models.user_profile import UserProfile
from onboarding.flow import run_onboarding
from widgets.html import render_profile_update_html

logger = get_logger(__name__)


@registry.register("set_asset_context")
async def on_set_asset_context(action):
    """Switch active server-side asset context without generating chat messages."""
    symbol = str(action.payload.get("value", "")).upper()
    if symbol not in KNOWN_ASSETS:
        return

    prev_asset: Asset | None = session.get("asset")
    if prev_asset and prev_asset.symbol in KNOWN_ASSETS and prev_asset.symbol != symbol:
        await save_coin_context(prev_asset.symbol)

    init_session_services(KNOWN_ASSETS[symbol])
    await restore_coin_context(symbol)
    replayed = await send_full_hydration(symbol)

    # Phase 6: No stale request_state re-emit on coin switch.
    # Hydration (send_full_hydration) already replays only terminal events.
    # If CoinSession has no active request, the coin just becomes active
    # without triggering any false "Building ..." processes.
    from runtime.session.state import get_coin_session

    cs = get_coin_session(symbol)
    if cs.active_request_id and cs.completion_state == "in_progress":
        # There's a genuinely active request — show compact paused status
        await send_request_state(
            "Execution paused — restart to continue",
            status="stopped",
            progress=90,
            request_kind="request",
            request_id=cs.active_request_id,
            asset_symbol=symbol,
        )

    profile: UserProfile = session.get("profile")
    if profile:
        await send_profile_state(profile)
        await send_credits_state(profile)
    await send_asset_state(KNOWN_ASSETS[symbol])
    if replayed == 0:
        await send_setup_state(symbol)

    pipeline_summary = session.get("pipeline_summary") or {}
    if pipeline_summary and replayed == 0:
        await send_pipeline_summary(
            run_id=str(pipeline_summary.get("runId", "")) or uuid.uuid4().hex[:12],
            scenario=str(pipeline_summary.get("scenario", "request")),
            asset_symbol=symbol,
            status=str(pipeline_summary.get("status", "completed")),
            stage_metrics_ms=dict(pipeline_summary.get("stageMetricsMs", {}) or {}),
            widget_completeness=dict(pipeline_summary.get("widgetCompleteness", {}) or {}),
            error=str(pipeline_summary.get("error", "") or ""),
            persist=False,
        )

    flow_state = session.get("flow_state") or {}
    if flow_state and replayed == 0:
        await send_flow_state(
            flow=str(flow_state.get("flow", "conversation")),
            status=str(flow_state.get("status", "active")),
            asset_symbol=symbol,
            context=str(flow_state.get("context", "")),
        )


@registry.register("hot_command")
async def on_hot_command(action):
    """Execute pinned hot-command button actions."""
    profile: UserProfile = session.get("profile")
    asset: Asset = session.get("asset")
    if not profile or not asset:
        await bus.send_message("Session not ready. Please refresh.")
        return

    command = str(action.payload.get("value", "")).strip().lower()

    if command == "dashboard":
        request_id, params = _action_request_meta("dashboard", asset.symbol)
        _log_action_intent(command, "dashboard", "handle_dashboard")
        await handle_dashboard(asset, profile, params)
        return
    if command == "market mood":
        request_id, params = _action_request_meta("sentiment", asset.symbol)
        _log_action_intent(command, "sentiment", "_execute_template")
        template = template_registry.get("sentiment")
        if template:
            await _execute_template(template, params, asset, profile)
        return
    if command == "feed":
        request_id, params = _action_request_meta("feed", asset.symbol)
        _log_action_intent(command, "feed", "handle_global_feed")
        await handle_global_feed(params)
        return
    if command == "today's alpha":
        request_id, params = _action_request_meta("trade_setup", asset.symbol)
        _log_action_intent(command, "daily_alpha", "_execute_template")
        template = template_registry.get("daily_alpha")
        if template:
            await _execute_template(template, params, asset, profile)
        return
    if command == "ideas":
        request_id, params = _action_request_meta("trade_ideas", asset.symbol)
        _log_action_intent(command, "ideas", "handle_trade_ideas")
        await handle_trade_ideas(asset, profile, params)
        return
    if command == "plan":
        request_id, params = _action_request_meta("trade_setup", asset.symbol)
        _log_action_intent(command, "trade_plan", "handle_trade_plan")
        await run_billed(
            profile,
            "trade_plan",
            source="hot_command",
            command=command,
            request_id=request_id,
            idempotency_key=f"hot:{request_id}:plan",
            operation=lambda: handle_trade_plan(asset, profile, params),
        )
        return
    if command == "analyze":
        request_id, params = _action_request_meta("analyze", asset.symbol)
        _log_action_intent(command, "analyze", "handle_btc_analysis")
        await run_billed(
            profile,
            "analyze",
            source="hot_command",
            command=command,
            request_id=request_id,
            idempotency_key=f"hot:{request_id}:analyze",
            operation=lambda: handle_btc_analysis(asset, profile, params),
        )
        return
    if command == "snapshot":
        request_id, params = _action_request_meta("analyze", asset.symbol)
        _log_action_intent(command, "snapshot", "handle_analyze")
        await run_billed(
            profile,
            "analyze",
            source="hot_command",
            command=command,
            request_id=request_id,
            idempotency_key=f"hot:{request_id}:snapshot",
            operation=lambda: handle_analyze(asset, profile, params),
        )
        return
    if command == "compare":
        request_id, params = _action_request_meta("compare", asset.symbol)
        _log_action_intent(command, "compare", "handle_compare")
        await handle_compare(asset, profile, params)
        return
    if command == "is token safe":
        request_id, params = _action_request_meta("token_safety", asset.symbol)
        _log_action_intent(command, "token_safety", "handle_token_safety")
        await handle_token_safety(asset, profile, {**params, "token": asset.symbol})
        return
    if command == "show whales":
        request_id, params = _action_request_meta("whale_tracker", asset.symbol)
        _log_action_intent(command, "whale_tracker", "_execute_template")
        template = template_registry.get("whale_tracker")
        if template:
            await _execute_template(template, params, asset, profile)
        return
    if command == "risk":
        request_id, params = _action_request_meta("risk", asset.symbol)
        _log_action_intent(command, "risk", "handle_risk_warning")
        await handle_risk_warning(asset, profile, params)
        return
    if command == "audit":
        request_id, params = _action_request_meta("audit", asset.symbol)
        _log_action_intent(command, "audit", "handle_decision_trace")
        await handle_decision_trace(asset, profile, params)
        return
    if command == "orders":
        request_id, params = _action_request_meta("orders", asset.symbol)
        _log_action_intent(command, "orders", "handle_orders_status")
        await handle_orders_status(asset, profile, params)
        return
    if command == "status":
        request_id, params = _action_request_meta("status", asset.symbol)
        _log_action_intent(command, "status", "handle_status")
        await handle_status(params)
        return
    if command == "model":
        request_id, params = _action_request_meta("model", asset.symbol)
        _log_action_intent(command, "model", "handle_model_info")
        await handle_model_info(params)
        return
    if command == "reset profile":
        request_id, params = _action_request_meta("profiling", asset.symbol)
        _log_action_intent(command, "reset_profile", "run_onboarding")
        await send_request_state(
            "Preparing profile",
            progress=35,
            request_kind="profiling",
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        profile = await run_onboarding()
        await update_profile(profile)
        await send_profile_state(profile)
        await send_credits_state(profile)
        profile_html = render_profile_update_html(profile)
        await send_widget(profile_html, "PROFILE_UPDATE")
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind="profiling",
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        return

    _log_action_intent(command, "unknown", "on_hot_command")


@registry.register("show_dashboard")
async def on_show_dashboard(action):
    """V7.0: Show auto-widget dashboard for a token."""
    profile: UserProfile = session.get("profile")
    asset: Asset = session.get("asset")
    if profile and asset:
        _request_id, params = _action_request_meta("dashboard", asset.symbol)
        await handle_dashboard(asset, profile, params)

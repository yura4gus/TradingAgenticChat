"""Chainlit action callbacks — extracted from app.py.

All @cl.action_callback handlers live here: confirm/cancel plans,
position management, quick actions, dashboard, setup generation, etc.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import chainlit as cl

from chat.billing import charge_task, ensure_can_run, run_billed
from chat.handlers import (
    WidgetBatch,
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
    send_pipeline_summary,
    send_profile_state,
    send_coin_state_replay,
    send_request_state,
    send_setup_state,
    send_widget,
)
from chat.session_state import (
    KNOWN_ASSETS,
    credit_manager,
    init_session_services,
    mcp,
    restore_coin_context,
    save_coin_context,
    template_registry,
    update_profile,
)
from chat.widget_contracts import validate_widget_payload
from context.snapshot import build_snapshot
from execution.financial_layer import FinancialLayer
from logging_config import get_logger
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.trade_plan import TradePlan
from models.user_profile import UserProfile
from onboarding.flow import run_onboarding
from widgets.html import (
    render_decision_trace_html,
    render_position_status_html,
    render_profile_update_html,
    render_risk_warning_html,
    render_trade_receipt_html,
)

logger = get_logger(__name__)


def _action_request_meta(kind: str, asset_symbol: str = "") -> tuple[str, dict[str, str]]:
    request_id = uuid.uuid4().hex[:10]
    return request_id, {
        "__request_id": request_id,
        "__request_kind": kind,
        "__asset_symbol": asset_symbol.upper(),
    }


def _log_action_intent(command: str, route: str, handler: str, source: str = "hot_command") -> None:
    logger.info(
        "Intent decision",
        extra={
            "event": "intent_decision",
            "query": command,
            "route": route,
            "handler": handler,
            "source": source,
        },
    )


# ---------------------------------------------------------------------------
# Quick action callbacks
# ---------------------------------------------------------------------------


@cl.action_callback("set_asset_context")
async def on_set_asset_context(action: cl.Action):
    """Switch active server-side asset context without generating chat messages."""
    symbol = str(action.payload.get("value", "")).upper()
    if symbol not in KNOWN_ASSETS:
        return

    prev_asset: Asset | None = cl.user_session.get("asset")
    if prev_asset and prev_asset.symbol in KNOWN_ASSETS and prev_asset.symbol != symbol:
        await save_coin_context(prev_asset.symbol)

    init_session_services(KNOWN_ASSETS[symbol])
    await restore_coin_context(symbol)
    replayed = await send_coin_state_replay(symbol)

    by_coin_requests = cl.user_session.get("request_states_by_coin", {}) or {}
    restored_request = by_coin_requests.get(symbol) or cl.user_session.get("request_state") or {}
    if restored_request and replayed == 0:
        stage = str(restored_request.get("stage", "Collecting context"))
        status = str(restored_request.get("status", "in_progress"))
        progress = int(restored_request.get("progress", 0) or 0)
        request_kind = str(restored_request.get("requestKind", "request"))
        request_id = str(restored_request.get("requestId", ""))

        # If we have a newer in-memory trace for this request, prefer its status.
        traces = cl.user_session.get("process_trace_map", {}) or {}
        trace = traces.get(request_id, {}) if request_id else {}
        trace_status = str(trace.get("status", "")).strip()
        trace_progress = int(trace.get("progress", 0) or 0)
        if trace_status:
            status = trace_status
        if trace_progress > progress:
            progress = trace_progress

        # Prevent dead loading after context switch: if stale in-progress state
        # is restored and no completion arrived, mark as stopped.
        updated_at = restored_request.get("updatedAt") or restored_request.get("createdAt")
        if status == "in_progress" and isinstance(updated_at, str):
            try:
                dt = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
                age = (datetime.now(timezone.utc) - dt).total_seconds()
                if age > 75:
                    status = "stopped"
                    stage = "Execution paused — restart to continue"
                    progress = max(progress, 90)
            except Exception:
                pass

        await send_request_state(
            stage,
            status=status,
            progress=progress,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=symbol,
        )

    profile: UserProfile = cl.user_session.get("profile")
    if profile:
        await send_profile_state(profile)
        await send_credits_state(profile)
    await send_asset_state(KNOWN_ASSETS[symbol])
    if replayed == 0:
        await send_setup_state(symbol)

    pipeline_summary = cl.user_session.get("pipeline_summary") or {}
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

    flow_state = cl.user_session.get("flow_state") or {}
    if flow_state and replayed == 0:
        await send_flow_state(
            flow=str(flow_state.get("flow", "conversation")),
            status=str(flow_state.get("status", "active")),
            asset_symbol=symbol,
            context=str(flow_state.get("context", "")),
        )


@cl.action_callback("hot_command")
async def on_hot_command(action: cl.Action):
    """Execute pinned hot-command button actions."""
    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")
    if not profile or not asset:
        await cl.Message(content="Session not ready. Please refresh.").send()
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


@cl.action_callback("show_dashboard")
async def on_show_dashboard(action: cl.Action):
    """V7.0: Show auto-widget dashboard for a token."""
    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")
    if profile and asset:
        _request_id, params = _action_request_meta("dashboard", asset.symbol)
        await handle_dashboard(asset, profile, params)


async def _handle_quick_action(action: cl.Action):
    """Handle quick action button clicks from welcome state."""
    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")
    if not profile or not asset:
        return

    route_request_id = uuid.uuid4().hex[:10]

    action_value = action.payload.get("value", "")
    logger.info(
        "Quick action triggered",
        extra={"event": "action_callback", "action": action_value},
    )

    if action.name == "qa_daily_alpha":
        params = {
            "__request_id": route_request_id,
            "__request_kind": "trade_setup",
            "__asset_symbol": asset.symbol,
        }
        await run_billed(
            profile,
            "trade_plan",
            source="quick_action",
            command="daily_alpha",
            request_id=route_request_id,
            idempotency_key=f"quick:{route_request_id}:daily_alpha",
            operation=lambda: handle_trade_plan(asset, profile, params),
        )
        return

    template = template_registry.get(action_value)
    if template:
        params = {
            "__request_id": route_request_id,
            "__request_kind": template.name,
            "__asset_symbol": asset.symbol,
        }
        await _execute_template(template, params, asset, profile)


# Register all quick action variants (each has a unique name for frontend dedup)
@cl.action_callback("quick_action")
async def on_quick_action(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_sentiment")
async def on_qa_sentiment(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_whale_tracker")
async def on_qa_whale_tracker(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_daily_alpha")
async def on_qa_daily_alpha(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_btc_analysis")
async def on_qa_btc_analysis(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_trade_ideas")
async def on_qa_trade_ideas(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_compare")
async def on_qa_compare(action: cl.Action):
    await _handle_quick_action(action)


# ---------------------------------------------------------------------------
# Confirm / Cancel plan
# ---------------------------------------------------------------------------


@cl.action_callback("confirm_execute")
async def on_confirm_execute(action: cl.Action):
    """V7.0: Confirm → Execute → Trade Receipt → Position Management."""
    profile: UserProfile = cl.user_session.get("profile")
    if not profile:
        await cl.Message(content="Session expired. Please refresh.").send()
        return

    if credit_manager.requires_deposit(profile, "confirm_execute"):
        await cl.Message(content=credit_manager.render_deposit_prompt()).send()
        return

    plan_id = action.payload.get("value", "")
    request_id = uuid.uuid4().hex[:10]
    setups: dict = cl.user_session.get("trade_setups", {})
    setup = setups.get(plan_id, {})
    plan = None

    if setup.get("planData"):
        try:
            plan = TradePlan.model_validate(setup["planData"])
        except Exception:
            plan = None

    if not plan:
        pending = cl.user_session.get("pending_plan")
        if pending and pending.plan_id == plan_id:
            plan = pending

    if not plan:
        await cl.Message(content="Plan not found or expired.").send()
        return

    await send_request_state(
        "Preparing execution logic",
        progress=12,
        request_kind="execution",
        request_id=request_id,
        asset_symbol=plan.asset,
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    if plan_id in setups:
        setups[plan_id]["status"] = "active"
        setups[plan_id]["executionStatus"] = "running"
        setups[plan_id]["confirmed"] = True
        setups[plan_id]["confirmedAt"] = now_iso
        setups[plan_id]["updatedAt"] = now_iso
        setups[plan_id]["_setup_version"] = setups[plan_id].get("_setup_version", 0) + 1
        cl.user_session.set("trade_setups", setups)
        await send_setup_state()
        await send_flow_state(
            "execution_flow",
            asset_symbol=plan.asset,
            context="executing confirmed setup",
        )

    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    if not financial_layer:
        await cl.Message(content="Financial layer not initialized.").send()
        return

    logger.info(
        "Executing trade plan",
        extra={"event": "action_callback", "action": "confirm_execute", "asset": plan.asset},
    )

    try:
        await send_request_state(
            "Submitting orders",
            progress=55,
            request_kind="execution",
            request_id=request_id,
            asset_symbol=plan.asset,
        )
        async with cl.Step(name="Execution", type="tool") as step:
            step.output = "Sending orders to financial layer..."
            position = await financial_layer.execute_plan(plan)
    except Exception as exc:
        setups = cl.user_session.get("trade_setups", {})
        if plan_id in setups:
            # Cancel wins the race: don't overwrite if status was set to
            # "cancelled" by a concurrent on_cancel_plan call.
            if setups[plan_id].get("status") != "cancelled":
                setups[plan_id]["status"] = "confirmed"
            setups[plan_id]["executionStatus"] = "failed"
            setups[plan_id]["updatedAt"] = datetime.now(timezone.utc).isoformat()
            setups[plan_id]["_setup_version"] = setups[plan_id].get("_setup_version", 0) + 1
            cl.user_session.set("trade_setups", setups)
        await save_coin_context(plan.asset)
        await send_setup_state(plan.asset)
        err_name = type(exc).__name__
        await cl.Message(content=f"Execution failed for setup `{plan_id}`: {err_name}").send()
        await send_request_state(
            "Execution failed",
            status="done",
            progress=100,
            request_kind="execution",
            request_id=request_id,
            asset_symbol=plan.asset,
        )
        return

    logger.info(
        "Plan executed",
        extra={
            "event": "plan_executed",
            "position_id": position.position_id,
            "asset": plan.asset,
        },
    )

    positions: dict = cl.user_session.get("positions", {})
    positions[position.position_id] = position
    cl.user_session.set("positions", positions)
    cl.user_session.set("pending_plan", None)
    setups = cl.user_session.get("trade_setups", {})
    if plan.plan_id in setups:
        setups[plan.plan_id]["status"] = "executed"
        setups[plan.plan_id]["executionStatus"] = "filled"
        setups[plan.plan_id]["executed"] = True
        setups[plan.plan_id]["executedAt"] = datetime.now(timezone.utc).isoformat()
        setups[plan.plan_id]["positionId"] = position.position_id
        setups[plan.plan_id]["updatedAt"] = datetime.now(timezone.utc).isoformat()
        setups[plan.plan_id]["_setup_version"] = setups[plan.plan_id].get("_setup_version", 0) + 1
        cl.user_session.set("trade_setups", setups)
    await save_coin_context(plan.asset)
    await send_setup_state(plan.asset)
    await send_flow_state("execution_flow", asset_symbol=plan.asset, context="position live")

    # Show receipt + position status in a single assistant message
    await send_request_state(
        "Building execution widgets",
        progress=82,
        request_kind="execution",
        request_id=request_id,
        asset_symbol=plan.asset,
    )
    mock = MockScenarios(asset=plan.asset)
    receipt = mock.trade_receipt(plan)
    receipt.position_id = position.position_id
    receipt = validate_widget_payload("TRADE_RECEIPT", receipt)
    position = validate_widget_payload("POSITION_STATUS", position)
    receipt_html = render_trade_receipt_html(receipt)
    pos_html = render_position_status_html(position)

    actions = [
        cl.Action(
            name="check_position",
            label="Refresh Status",
            payload={"value": position.position_id},
        ),
        cl.Action(
            name="move_stop_be",
            label="Stop -> Breakeven",
            payload={"value": position.position_id},
        ),
        cl.Action(
            name="partial_close",
            label="Close 50%",
            payload={"value": position.position_id},
        ),
        cl.Action(
            name="show_risk_warning",
            label="Risk Check",
            payload={"value": position.position_id},
        ),
        cl.Action(
            name="cancel_position",
            label="Cancel All",
            payload={"value": position.position_id},
        ),
    ]

    batch = WidgetBatch()
    batch.add_widget(receipt_html, "TRADE_RECEIPT", plan.asset)
    batch.add_widget(pos_html, "POSITION_STATUS", plan.asset)
    batch.add_note("**Position is live.** Use the buttons below to manage it.")
    await batch.send(actions=actions)
    await send_request_state(
        "Execution ready",
        status="done",
        progress=100,
        request_kind="execution",
        request_id=request_id,
        asset_symbol=plan.asset,
    )


@cl.action_callback("show_trace")
async def on_show_trace(action: cl.Action):
    """Show decision trace for a plan."""
    asset: Asset = cl.user_session.get("asset")
    plan_id = action.payload.get("value", "")
    setups: dict = cl.user_session.get("trade_setups", {})
    setup = setups.get(plan_id, {})
    plan = None
    if setup.get("planData"):
        try:
            plan = TradePlan.model_validate(setup["planData"])
        except Exception:
            plan = None
    if not plan:
        pending = cl.user_session.get("pending_plan")
        if pending and pending.plan_id == plan_id:
            plan = pending

    if not asset or not plan:
        await cl.Message(content="No active plan to trace.").send()
        return

    mock = MockScenarios(asset=asset.symbol)
    trace = mock.decision_trace(plan)
    trace = validate_widget_payload("DECISION_TRACE", trace)
    html = render_decision_trace_html(trace)
    await send_widget(html, "DECISION_TRACE", asset.symbol)


@cl.action_callback("show_risk_warning")
async def on_show_risk_warning(action: cl.Action):
    """Show risk warning for a position."""
    asset: Asset = cl.user_session.get("asset")
    if not asset:
        await cl.Message(content="No active asset. Please select a token.").send()
        return
    mock = MockScenarios(asset=asset.symbol)
    warning = mock.risk_warning()
    warning.position_id = action.payload.get("value", "")
    warning = validate_widget_payload("RISK_WARNING", warning)
    html = render_risk_warning_html(warning)
    await send_widget(html, "RISK_WARNING", asset.symbol)


@cl.action_callback("cancel_plan")
async def on_cancel_plan(action: cl.Action):
    plan_id = action.payload.get("value", "")

    # Idempotent guard: if already cancelled, return early without re-emitting state.
    setups_check: dict = cl.user_session.get("trade_setups", {})
    if plan_id in setups_check and setups_check[plan_id].get("status") == "cancelled":
        await cl.Message(content="Setup already cancelled.").send()
        return

    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Updating setup state",
        progress=50,
        request_kind="modify_setup",
        request_id=request_id,
    )
    current = cl.user_session.get("pending_plan")
    if current and current.plan_id == plan_id:
        cl.user_session.set("pending_plan", None)

    setups: dict = cl.user_session.get("trade_setups", {})
    if plan_id in setups:
        if setups[plan_id].get("status") in {"cancelled", "expired"}:
            asset_symbol = setups.get(plan_id, {}).get("asset") or ""
            await send_setup_state(asset_symbol)
            await send_request_state(
                "Setup cancelled",
                status="done",
                progress=100,
                request_kind="modify_setup",
                request_id=request_id,
                asset_symbol=asset_symbol,
            )
            return
        if setups[plan_id].get("status") == "executed":
            await cl.Message(
                content=("Setup already executed. Use **Close Setup** to stop tracking this idea.")
            ).send()
            await send_request_state(
                "Setup update blocked",
                status="done",
                progress=100,
                request_kind="modify_setup",
                request_id=request_id,
                asset_symbol=setups.get(plan_id, {}).get("asset") or "",
            )
            return
        setups[plan_id]["status"] = "cancelled"
        setups[plan_id]["executionStatus"] = "cancelled"
        setups[plan_id]["updatedAt"] = datetime.now(timezone.utc).isoformat()
        setups[plan_id]["_setup_version"] = setups[plan_id].get("_setup_version", 0) + 1
        cl.user_session.set("trade_setups", setups)

    asset_symbol = setups.get(plan_id, {}).get("asset") or (current.asset if current else "")
    await save_coin_context(asset_symbol or None)
    await send_setup_state(asset_symbol)
    await send_flow_state(
        "setup_flow",
        status="idle",
        asset_symbol=asset_symbol,
        context="setup cancelled",
    )
    await cl.Message(content="Trade plan cancelled.").send()
    await send_request_state(
        "Setup cancelled",
        status="done",
        progress=100,
        request_kind="modify_setup",
        request_id=request_id,
        asset_symbol=asset_symbol,
    )


@cl.action_callback("close_setup")
async def on_close_setup(action: cl.Action):
    """Close setup tracking without closing any live position."""
    plan_id = action.payload.get("value", "")

    # Idempotent guard: if already expired or closed, return early.
    setups_check: dict = cl.user_session.get("trade_setups", {})
    if plan_id in setups_check and setups_check[plan_id].get("status") in {"expired", "closed"}:
        await cl.Message(content="Setup already closed.").send()
        return

    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Updating setup state",
        progress=50,
        request_kind="modify_setup",
        request_id=request_id,
    )
    setups: dict = cl.user_session.get("trade_setups", {})
    if plan_id not in setups:
        await cl.Message(content="Setup not found.").send()
        return

    setup = setups[plan_id]
    prev_status = setup.get("status", "draft")
    if prev_status in {"expired", "cancelled"}:
        asset_symbol = setup.get("asset", "")
        await send_setup_state(asset_symbol)
        await send_request_state(
            "Setup closed",
            status="done",
            progress=100,
            request_kind="modify_setup",
            request_id=request_id,
            asset_symbol=asset_symbol,
        )
        return
    setup["status"] = "expired"
    setup["executionStatus"] = setup.get("executionStatus") or "closed"
    setup["updatedAt"] = datetime.now(timezone.utc).isoformat()
    setup["closedAt"] = setup["updatedAt"]
    setup["_setup_version"] = setup.get("_setup_version", 0) + 1
    cl.user_session.set("trade_setups", setups)

    asset_symbol = setup.get("asset", "")
    await save_coin_context(asset_symbol or None)
    await send_setup_state(asset_symbol)
    await send_flow_state(
        "setup_flow",
        status="idle",
        asset_symbol=asset_symbol,
        context="setup closed",
    )
    await cl.Message(
        content=(
            f"Setup `{plan_id}` marked as closed (previous status: `{prev_status}`). "
            "This closes setup tracking only and does not close any live position."
        )
    ).send()
    await send_request_state(
        "Setup updated",
        status="done",
        progress=100,
        request_kind="modify_setup",
        request_id=request_id,
        asset_symbol=asset_symbol,
    )


@cl.action_callback("dismiss")
async def on_dismiss(action: cl.Action):
    pass


@cl.action_callback("generate_setup")
async def on_generate_setup(action: cl.Action):
    """V7.0: Generate setup from dashboard data."""
    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")
    if not profile or not asset:
        return
    request_id = uuid.uuid4().hex[:10]
    params = {"__request_id": request_id, "__request_kind": "trade_setup"}
    await run_billed(
        profile,
        "trade_plan",
        source="action_generate_setup",
        command="generate_setup",
        request_id=request_id,
        idempotency_key=f"generate_setup:{request_id}:{asset.symbol}",
        operation=lambda: handle_trade_plan(asset, profile, params),
    )


@cl.action_callback("apply_setup")
async def on_apply_setup(action: cl.Action):
    """Apply a setup from the global feed to generate a trade plan."""
    profile: UserProfile = cl.user_session.get("profile")
    asset_symbol = action.payload.get("value", "")
    asset = KNOWN_ASSETS.get(asset_symbol)
    if asset and profile:
        _request_id, params = _action_request_meta("trade_setup", asset.symbol)
        await handle_trade_plan(asset, profile, params)


# ---------------------------------------------------------------------------
# Position management callbacks
# ---------------------------------------------------------------------------


@cl.action_callback("check_position")
async def on_check_position(action: cl.Action):
    from agents.position_agent import PositionAgent

    action_value = action.payload.get("value", "")
    positions: dict = cl.user_session.get("positions", {})
    position = positions.get(action_value)
    if not position:
        await cl.Message(content="Position not found.").send()
        return

    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")
    if not profile or not asset:
        await cl.Message(content="Session expired. Please refresh.").send()
        return

    position_agent: PositionAgent = cl.user_session.get("position_agent")
    if not position_agent:
        await cl.Message(content="Position agent not initialized.").send()
        return

    snapshot = await build_snapshot(
        asset=asset.symbol,
        user_id=profile.user_id,
        timeframes=profile.analysis_config.default_timeframes,
        mcp=mcp,
    )
    position = position_agent.evaluate(position, snapshot, profile)
    positions[action_value] = position
    await save_coin_context(asset.symbol)

    html = render_position_status_html(position)
    await send_widget(html, "POSITION_STATUS", asset.symbol)


@cl.action_callback("move_stop_be")
async def on_move_stop_breakeven(action: cl.Action):
    action_value = action.payload.get("value", "")
    positions: dict = cl.user_session.get("positions", {})
    position = positions.get(action_value)
    if not position:
        await cl.Message(content="Position not found.").send()
        return

    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    if not financial_layer:
        await cl.Message(content="Financial layer not initialized.").send()
        return
    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Preparing execution logic",
        progress=25,
        request_kind="execution",
        request_id=request_id,
    )
    async with cl.Step(name="Modify Stop", type="tool") as step:
        step.output = f"Moving stop to breakeven (${position.entry_avg:,.2f})..."
        result = await financial_layer.modify_stop(action_value, position.entry_avg)

    await cl.Message(
        content=(
            f"Stop-loss moved to breakeven: **${position.entry_avg:,.2f}**\n"
            f"Status: {result.get('status', 'unknown')}"
        )
    ).send()
    await send_request_state(
        "Execution update ready",
        status="done",
        progress=100,
        request_kind="execution",
        request_id=request_id,
        asset_symbol=position.asset,
    )


@cl.action_callback("partial_close")
async def on_partial_close(action: cl.Action):
    action_value = action.payload.get("value", "")
    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    if not financial_layer:
        await cl.Message(content="Financial layer not initialized.").send()
        return
    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Preparing execution logic",
        progress=25,
        request_kind="execution",
        request_id=request_id,
    )
    async with cl.Step(name="Partial Close", type="tool") as step:
        step.output = "Closing 50% of position..."
        result = await financial_layer.partial_close(action_value, 50.0)

    await cl.Message(
        content=(
            f"Partial close executed: **50%** of position\n"
            f"Status: {result.get('status', 'unknown')}"
        )
    ).send()
    await send_request_state(
        "Execution update ready",
        status="done",
        progress=100,
        request_kind="execution",
        request_id=request_id,
    )


@cl.action_callback("cancel_position")
async def on_cancel_position(action: cl.Action):
    action_value = action.payload.get("value", "")
    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    if not financial_layer:
        await cl.Message(content="Financial layer not initialized.").send()
        return
    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Preparing execution logic",
        progress=25,
        request_kind="execution",
        request_id=request_id,
    )
    async with cl.Step(name="Cancel Orders", type="tool") as step:
        step.output = "Cancelling all orders..."
        result = await financial_layer.cancel_orders(action_value)

    positions: dict = cl.user_session.get("positions", {})
    if action_value in positions:
        del positions[action_value]
        cl.user_session.set("positions", positions)
    current_asset: Asset | None = cl.user_session.get("asset")
    await save_coin_context((current_asset.symbol if current_asset else None) or action_value)

    await cl.Message(
        content=f"All orders cancelled.\nStatus: {result.get('status', 'unknown')}"
    ).send()
    await send_request_state(
        "Execution update ready",
        status="done",
        progress=100,
        request_kind="execution",
        request_id=request_id,
    )


# ---------------------------------------------------------------------------
# Template executor (used by on_quick_action and on_message)
# ---------------------------------------------------------------------------


async def _execute_template(template, params: dict, asset: Asset, profile: UserProfile):
    """Execute a use case template with credit checks and access control."""
    from chat.handlers import TEMPLATE_HANDLERS

    if not await ensure_can_run(
        profile,
        template.credit_cost,
        requires_deposit=bool(template.requires_deposit),
        deposit_task_type=template.credit_cost,
    ):
        return

    handler = TEMPLATE_HANDLERS.get(template.name)
    if not handler:
        await cl.Message(content=f"Template `{template.name}` is not yet implemented.").send()
        return

    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Collecting context",
        progress=20,
        request_kind=template.name,
        request_id=request_id,
    )

    enriched_params = {**params, "__request_id": request_id, "__request_kind": template.name}
    await handler(asset, profile, enriched_params)
    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=template.name,
        request_id=request_id,
    )

    await charge_task(
        profile,
        template.credit_cost,
        source="template",
        command=template.name,
        request_id=request_id,
        idempotency_key=f"template:{request_id}:{template.name}",
        metadata={"template": template.name},
    )


# Re-export for use in app.py router
execute_template = _execute_template

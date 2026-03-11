"""Inline command dispatchers — small handlers without a dedicated service.

Extracted from command_router.py to keep it focused on dispatch logic.
"""

from __future__ import annotations

from runtime.session.adapter import session
from runtime.session.state import (
    credit_manager,
    init_agent,
    save_coin_context,
    update_profile,
)
from chat.message_bus import bus
from logging_config import get_logger
from models.asset import Asset
from models.user_profile import UserProfile

logger = get_logger(__name__)


async def dispatch_help(
    asset: Asset,
    send_widget,
    send_request_state,
    request_kind: str,
    request_id: str,
    render_command_catalog_html,
) -> None:
    """Render the help / command catalog widget."""
    from chat.help import build_catalog_tuples
    from runtime.session.state import DEFAULT_ASSET_SYMBOL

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


async def dispatch_settings(
    profile: UserProfile,
    asset: Asset,
    send_widget,
    send_request_state,
    request_kind: str,
    request_id: str,
    render_profile_update_html,
) -> None:
    """Show current profile settings."""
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


async def dispatch_reset_profile(
    profile: UserProfile,
    asset: Asset,
    send_widget,
    send_request_state,
    request_kind: str,
    request_id: str,
    render_profile_update_html,
    run_onboarding,
) -> None:
    """Re-run onboarding and reset profile."""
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


async def dispatch_credits(
    profile: UserProfile,
    asset: Asset,
    send_request_state,
    request_kind: str,
    request_id: str,
) -> None:
    """Show credits balance."""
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


async def dispatch_context_intent(
    context_intent: str,
    text_lower: str,
    profile: UserProfile,
    asset: Asset,
    *,
    request_kind: str,
    request_id: str,
    request_meta: dict,
    asset_from_text,
    log_intent_decision,
    handle_orders_status,
    handle_decision_trace,
    handle_status,
    send_request_state,
) -> None:
    """Handle context-dependent intents (orders, setup confirm/cancel/close, etc.)."""
    target = asset_from_text(text_lower, asset)

    if context_intent == "orders":
        meta = {**request_meta, "__asset_symbol": target.symbol}
        log_intent_decision(text_lower, "orders", "handle_orders_status", "context")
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
        log_intent_decision(text_lower, "setup_modify", "handle_decision_trace", "context")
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
        log_intent_decision(text_lower, "setup_confirm", "show_setup_actions", "context")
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
        log_intent_decision(text_lower, "execution_state", "handle_status", "context")
        await handle_status(request_meta)
        return

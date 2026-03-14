"""Summary handlers — natural language, profiling, status, global feed, model info.

Phase 8: Wrapped with ``handler_span`` for structured observability.
"""

from __future__ import annotations

import json
import re

from activities.llm_summary import generate_and_send_summary
from activities.process_flow import process_flow
from chat.billing import run_billed
from chat.handlers.state_emitters import (
    send_flow_state,
    send_llm_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.requests.context import handler_span
from runtime.session.adapter import session
from runtime.session.state import (
    KNOWN_ASSETS,
    mcp,
    save_coin_context,
    update_profile,
)
from logging_config import get_logger
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_news_html,
    render_onchain_event_html,
    render_position_status_html,
)

logger = get_logger(__name__)


async def handle_status(params: dict | None = None):
    """Show status of all active positions for this asset."""
    async with handler_span("status", params=params, fallback_kind="status") as ctx:
        asset: Asset | None = session.get("asset")
        symbol = asset.symbol if asset else ""

        async with process_flow(ctx.request_id, ctx.request_kind, symbol) as flow:
            await flow.step("snapshot")
            positions: dict = session.get("positions", {})

            if not positions:
                await send_flow_state(
                    "execution_flow",
                    status="idle",
                    asset_symbol=symbol,
                    context="no active positions",
                )
                await bus.send_message("No active positions for this asset.")
                await flow.finish("No positions", outcome="No active positions.")
                return

            await send_flow_state(
                "execution_flow",
                asset_symbol=symbol,
                context="checking active positions",
            )
            await flow.complete("snapshot")

            items = list(positions.items())
            for idx, (_pos_id, position) in enumerate(items, start=1):
                step_id = f"position_{idx}"
                await flow.step(step_id, label=f"Position {idx}/{len(items)}")
                html = render_position_status_html(position)
                await send_widget(html, "POSITION_STATUS", position.asset)
                await flow.complete(step_id, widget_type="POSITION_STATUS")

            await generate_and_send_summary(
                mcp,
                "POSITION_STATUS",
                symbol,
                {
                    "count": len(items),
                    "assets": [getattr(p, "asset", "") for _, p in items],
                },
            )

            from chat.outcome_builder import build_status_outcome

            await flow.finish(
                f"{len(items)} positions shown", outcome=build_status_outcome(positions)
            )


async def handle_global_feed(params: dict | None = None):
    """Show the global feed with live events, setups, and alerts."""
    async with handler_span("global_feed", params=params, fallback_kind="feed") as ctx:
        async with process_flow(ctx.request_id, ctx.request_kind, "") as flow:
            await flow.step("snapshot")
            feed_items = await mcp.get_global_feed()
            await flow.complete("snapshot")

            first_setup_asset = ""
            total = len(feed_items)
            for idx, item in enumerate(feed_items, start=1):
                step_id = f"feed_{idx}"
                await flow.step(step_id, label=f"Feed item {idx}/{total}")

                card = item["content"]

                if item["type"] == "ONCHAIN_EVENT":
                    html = render_onchain_event_html(card)
                    await send_widget(html, "ONCHAIN_EVENT")
                elif item["type"] == "NEWS":
                    html = render_news_html(card)
                    await send_widget(html, "NEWS")
                elif item["type"] == "SETUP":
                    if not first_setup_asset:
                        first_setup_asset = card.asset
                    await bus.send_message(
                        f"**SETUP** — {card.asset} {card.side} — {item['age']}\n\n"
                        f'"{card.thesis_short}"\n'
                        f"Entry: ${card.entry_price:,.0f} | SL: {card.sl_pct}%"
                    )

                await flow.complete(step_id)

            actions: list[dict] = []
            if first_setup_asset:
                actions.append(
                    {
                        "name": "apply_setup",
                        "label": "Apply Order",
                        "payload": {"value": first_setup_asset},
                        "tooltip": "Apply this setup to the order panel",
                    }
                )

            if actions:
                await bus.ask_action("Apply setup to order panel?", actions)

            await generate_and_send_summary(
                mcp,
                "GLOBAL_FEED",
                "",
                {
                    "total_items": total,
                    "types": [item["type"] for item in feed_items],
                },
            )

            from chat.outcome_builder import build_feed_outcome

            await flow.finish(f"{total} feed items shown", outcome=build_feed_outcome(feed_items))


async def handle_model_info(params: dict | None = None):
    """Show current LLM provider information."""
    async with handler_span("model_info", params=params, fallback_kind="model") as ctx:
        async with process_flow(ctx.request_id, ctx.request_kind, "") as flow:
            await flow.step("snapshot")
            await send_llm_state()
            await flow.complete("snapshot")
            await flow.finish("Model info ready", outcome="LLM provider info displayed.")


async def handle_natural_language(
    text: str,
    asset: Asset,
    profile: UserProfile,
    params: dict | None = None,
):
    """Handle free-form messages by interpreting intent."""
    async with handler_span("natural_language", asset, params, fallback_kind="follow_up") as ctx:
        request_id = ctx.request_id
        request_kind = ctx.request_kind

        analyze_keywords = [
            "look",
            "check",
            "market",
            "price",
            "analysis",
            "snapshot",
            "context",
        ]
        plan_keywords = [
            "buy",
            "sell",
            "long",
            "short",
            "entry",
            "trade",
            "open",
            "setup",
        ]
        manage_keywords = ["take profit", "stop", "close", "exit", "move", "tp", "sl"]

        lowered = text.lower()
        token_match = re.search(r"\b(btc|eth|sol|bnb|arb)\b", lowered)
        target_asset = (
            KNOWN_ASSETS.get(token_match.group(1).upper(), asset) if token_match else asset
        )
        pending_plan = session.get("pending_plan")
        setups: dict = session.get("trade_setups", {}) or {}
        positions: dict = session.get("positions", {}) or {}

        def _match(keywords: list[str]) -> bool:
            for kw in keywords:
                if re.search(rf"\b{re.escape(kw)}\b", lowered):
                    return True
            return False

        # Help is now handled by the command router before reaching NL fallback.
        from chat.intent_router import is_help_query

        if is_help_query(text):
            from chat.help import build_catalog_tuples
            from widgets.html import render_command_catalog_html

            token = asset.symbol
            commands = build_catalog_tuples(token)
            html = render_command_catalog_html(commands, asset=token, include_styles=True)
            await send_widget(html, "COMMAND_CATALOG", token)
            return
        elif "orders" in lowered or "order status" in lowered:
            from chat.services.orders_service import handle_orders_status

            await handle_orders_status(
                target_asset,
                params={"__request_id": request_id, "__request_kind": "orders"},
            )
        elif "cancel all" in lowered and ("order" in lowered or positions):
            kept = {}
            removed = 0
            for pos_id, pos in positions.items():
                if str(getattr(pos, "asset", "")).upper() == target_asset.symbol:
                    removed += 1
                    continue
                kept[pos_id] = pos
            session.set("positions", kept)
            await save_coin_context(target_asset.symbol)
            await bus.send_message(
                f"Cancelled tracking for {removed} active order(s) on {target_asset.symbol}."
            )
        elif ("modify" in lowered or "update" in lowered) and (
            "order" in lowered or "plan" in lowered or "setup" in lowered
        ):
            from chat.services.orders_service import handle_decision_trace

            if pending_plan or setups:
                await handle_decision_trace(
                    target_asset,
                    profile,
                    {"__request_id": request_id, "__request_kind": "modify_setup"},
                )
                await bus.send_message(
                    "Modify flow detected. Review trace above and use"
                    " setup actions (Confirm / Cancel / Close Setup)."
                )
            else:
                await bus.send_message("No active setup to modify for this asset.")
        elif "cancel" in lowered and ("plan" in lowered or "setup" in lowered):
            from chat.setup_manager import setup_manager

            latest_id = next(reversed(setups.keys()), None) if setups else None
            if latest_id:
                cancelled = await setup_manager.cancel_setup(latest_id, source="natural_language")
                if cancelled:
                    await bus.send_message(f"Setup `{latest_id}` cancelled.")
                else:
                    await bus.send_message("Setup already in terminal state.")
            else:
                await bus.send_message("No active setup to cancel.")
        elif _match(plan_keywords):
            from chat.services.trade_service import handle_trade_plan

            await run_billed(
                profile,
                "trade_plan",
                source="natural_language",
                command=text,
                operation=lambda: handle_trade_plan(
                    asset,
                    profile,
                    {"__request_id": request_id, "__request_kind": "trade_setup"},
                ),
            )
        elif _match(manage_keywords):
            await handle_status({"__request_id": request_id, "__request_kind": "status"})
        elif _match(analyze_keywords):
            from chat.services.analysis_service import handle_analyze

            await run_billed(
                profile,
                "analyze",
                source="natural_language",
                command=text,
                operation=lambda: handle_analyze(
                    asset,
                    profile,
                    {"__request_id": request_id, "__request_kind": "analyze"},
                ),
            )
        else:
            # Conversational follow-up with process_flow
            async with process_flow(request_id, request_kind, target_asset.symbol) as flow:
                await flow.step("reviewing")

                # LLM-powered conversational follow-up
                if mcp.has_llm_research:
                    # Build context from recent widgets and session state
                    widget_context_parts = []
                    last_snapshot = session.get("last_snapshot")
                    if last_snapshot:
                        if isinstance(last_snapshot, dict):
                            snap_asset = str(last_snapshot.get("asset") or target_asset.symbol)
                            snap_technical = last_snapshot.get("technical")
                            snap_risk_flags = last_snapshot.get("risk_flags")
                        else:
                            snap_asset = str(getattr(last_snapshot, "asset", target_asset.symbol))
                            snap_technical = getattr(last_snapshot, "technical", None)
                            snap_risk_flags = getattr(last_snapshot, "risk_flags", None)
                        widget_context_parts.append(
                            f"Last snapshot for {snap_asset}: "
                            f"technical={json.dumps(snap_technical, default=str)[:500]}, "
                            f"risk_flags={snap_risk_flags}"
                        )
                    pipeline_summary = session.get("pipeline_summary")
                    if pipeline_summary:
                        widget_context_parts.append(
                            f"Last pipeline: {pipeline_summary.get('scenario', '')} "
                            f"status={pipeline_summary.get('status', '')}"
                        )
                    if setups:
                        latest_setup = list(setups.values())[-1]
                        widget_context_parts.append(
                            f"Active setup: {latest_setup.get('asset', '')} "
                            f"{latest_setup.get('side', '')} "
                            f"entry={latest_setup.get('entry', '')} "
                            f"status={latest_setup.get('status', '')}"
                        )

                    widget_context = "\n".join(widget_context_parts) if widget_context_parts else ""
                    answer = await mcp.generate_followup(
                        text,
                        target_asset.symbol,
                        widget_context,
                    )
                    if answer:
                        await bus.send_message(answer)
                        await flow.complete("reviewing")
                        await flow.finish(
                            "Follow-up ready", outcome=f"{target_asset.symbol} follow-up answered."
                        )
                        return

                await bus.send_message(
                    "I couldn't fully map that to a command, but I kept your current flow context. "
                    "Try a direct action like `orders ETH`, `modify plan`, `cancel all ETH`, or `plan`."
                )
                await flow.complete("reviewing")
                await flow.finish("Follow-up ready", outcome="Could not map to a direct command.")


async def handle_profiling(asset: Asset, profile: UserProfile, params: dict):
    """Template: profile setup / onboarding."""
    async with handler_span("profiling", asset, params, fallback_kind="profiling") as ctx:
        from onboarding.flow import run_onboarding
        from widgets.html import render_profile_update_html as _render_profile

        async with process_flow(ctx.request_id, ctx.request_kind, asset.symbol) as flow:
            await flow.step("snapshot")
            new_profile = await run_onboarding()
            await update_profile(new_profile)
            await flow.complete("snapshot")

            await flow.step("analyzing")
            html = _render_profile(new_profile)
            await send_widget(html, "PROFILE_UPDATE")
            await flow.complete("analyzing", widget_type="PROFILE_UPDATE")
            await flow.finish("Profile ready", outcome="Trading profile updated.")


async def handle_profile_recast(asset: Asset, profile: UserProfile, params: dict):
    """Template: profile recast — re-run onboarding."""
    await handle_profiling(asset, profile, params)

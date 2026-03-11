"""Orders handlers — orders status, decision trace, position management, levels.

Phase 8: Wrapped with ``handler_span`` for structured observability.
"""

from __future__ import annotations

from activities.llm_summary import fetch_with_llm_fallback, generate_and_send_summary
from chat.handlers.state_emitters import (
    _request_meta,
    send_flow_state,
    send_request_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.requests.context import handler_span
from runtime.session.state import mcp
from chat.widget_contracts import validate_widget_payload
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_decision_trace_html,
    render_levels_html,
    render_orders_status_html,
)


async def handle_orders_status(asset, profile: UserProfile = None, params: dict = None):
    """Show orders status."""
    _asset = asset if isinstance(asset, Asset) else None
    async with handler_span("orders_status", _asset, params, fallback_kind="orders") as ctx:
        asset_sym = asset.symbol if isinstance(asset, Asset) else str(asset)
        symbol = asset.symbol if isinstance(asset, Asset) else asset
        await send_flow_state(
            "orders_flow",
            asset_symbol=asset_sym,
            context="checking active orders",
        )
        await send_request_state(
            "Collecting context",
            progress=30,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
        )

        if mcp.has_llm_research:
            await send_request_state(
                "AI checking orders",
                progress=55,
                request_kind=ctx.request_kind,
                request_id=ctx.request_id,
            )

        from widgets.html.orders_status import OrderInfo, OrdersStatusData

        def _raw_to_orders(raw):
            order_list = [OrderInfo(**o) for o in raw.get("orders", [])]
            return OrdersStatusData(
                asset=raw.get("asset", symbol),
                orders=order_list,
                total_pending=raw.get("total_pending", 0),
                total_filled=raw.get("total_filled", 0),
                avg_fill_price=raw.get("avg_fill_price", 0),
            )

        orders = await fetch_with_llm_fallback(
            mcp,
            "ORDERS_STATUS",
            symbol,
            "ORDERS_STATUS",
            f"Generate realistic order status data for {symbol}.",
            None,
            lambda: MockScenarios(asset=symbol).orders_status(),
            raw_to_model=_raw_to_orders,
        )

        html = render_orders_status_html(orders)
        await send_widget(html, "ORDERS_STATUS", symbol)

        await generate_and_send_summary(
            mcp,
            "ORDERS_STATUS",
            symbol,
            orders.__dict__ if hasattr(orders, "__dict__") else {},
        )

        await send_request_state(
            "Analysis ready",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
        )


async def handle_decision_trace(asset, profile: UserProfile = None, params: dict = None):
    """Show decision audit trace."""
    _asset = asset if isinstance(asset, Asset) else None
    async with handler_span("decision_trace", _asset, params, fallback_kind="audit") as ctx:
        symbol = asset.symbol if isinstance(asset, Asset) else asset
        await send_request_state(
            "Collecting context",
            progress=30,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
        )

        if mcp.has_llm_research:
            await send_request_state(
                "AI building decision trace",
                progress=55,
                request_kind=ctx.request_kind,
                request_id=ctx.request_id,
            )

        from widgets.html.decision_trace import DecisionTraceData, TraceSignal

        def _raw_to_trace(raw):
            signals = [TraceSignal(**s) for s in raw.get("signals", [])]
            return DecisionTraceData(
                asset=raw.get("asset", symbol),
                decision=raw.get("decision", "HOLD"),
                confidence=raw.get("confidence", 50),
                signals=signals,
                critical_factors=raw.get("critical_factors", []),
                risk_flags=raw.get("risk_flags", []),
                plan_id=raw.get("plan_id", ""),
            )

        trace = await fetch_with_llm_fallback(
            mcp,
            "DECISION_TRACE",
            symbol,
            "DECISION_TRACE",
            f"Generate a realistic decision audit trace for {symbol}. "
            "Show what signals an AI trading agent would use to make a decision.",
            None,
            lambda: MockScenarios(asset=symbol).decision_trace(),
            raw_to_model=_raw_to_trace,
        )

        trace = validate_widget_payload("DECISION_TRACE", trace)
        html = render_decision_trace_html(trace)
        await send_widget(html, "DECISION_TRACE", symbol)

        await generate_and_send_summary(mcp, "DECISION_TRACE", symbol, trace.__dict__)

        await send_request_state(
            "Analysis ready",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
        )


async def handle_orders_status_template(asset: Asset, profile: UserProfile, params: dict):
    """Template adapter: orders status."""
    await handle_orders_status(asset, profile, params)


async def handle_position_management(asset: Asset, profile: UserProfile, params: dict):
    """Template: position management — show status + actions."""
    async with handler_span("position_management", asset, params, fallback_kind="status") as ctx:
        from chat.services.summary_service import handle_status

        await handle_status({"__request_id": ctx.request_id, "__request_kind": ctx.request_kind})


async def handle_level_monitoring(asset: Asset, profile: UserProfile, params: dict):
    """Template: level monitoring / alerts."""
    async with handler_span("level_monitoring", asset, params, fallback_kind="analyze") as ctx:
        await send_request_state(
            "Collecting context",
            progress=25,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        await bus.send_step_output("Levels", f"Fetching key levels for {asset.symbol}...")
        card = await mcp.get_levels(asset.symbol)

        html = render_levels_html(card)
        await send_request_state(
            "Building levels widget",
            progress=78,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        await send_widget(html, "LEVELS", asset.symbol)
        await bus.send_message("Level alert system — coming in next release.")
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )


async def handle_decision_audit_template(asset: Asset, profile: UserProfile, params: dict):
    """Template adapter: decision audit."""
    await handle_decision_trace(asset, profile, params)

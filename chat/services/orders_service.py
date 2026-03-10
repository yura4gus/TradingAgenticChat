"""Orders handlers — orders status, decision trace, position management, levels."""

from __future__ import annotations

from chat.handlers.state_emitters import (
    _request_meta,
    send_flow_state,
    send_request_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.session.adapter import session
from chat.session_state import mcp
from chat.widget_contracts import validate_widget_payload
from logging_config import get_logger
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_decision_trace_html,
    render_levels_html,
    render_orders_status_html,
    render_position_status_html,
)

logger = get_logger(__name__)


async def handle_orders_status(asset, profile: UserProfile = None, params: dict = None):
    """Show orders status."""
    request_id, request_kind = _request_meta(params, "orders")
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
        request_kind=request_kind,
        request_id=request_id,
    )

    orders = None
    # Try LLM research
    if mcp.has_llm_research:
        await send_request_state(
            "AI checking orders",
            progress=55,
            request_kind=request_kind,
            request_id=request_id,
        )
        from llm.research import WIDGET_SCHEMAS
        from widgets.html.orders_status import OrderInfo, OrdersStatusData

        raw = await mcp._llm_research.generate_widget_data(
            "ORDERS_STATUS",
            symbol,
            WIDGET_SCHEMAS["ORDERS_STATUS"],
            f"Generate realistic order status data for {symbol}.",
        )
        if raw:
            try:
                order_list = [OrderInfo(**o) for o in raw.get("orders", [])]
                orders = OrdersStatusData(
                    asset=raw.get("asset", symbol),
                    orders=order_list,
                    total_pending=raw.get("total_pending", 0),
                    total_filled=raw.get("total_filled", 0),
                    avg_fill_price=raw.get("avg_fill_price", 0),
                )
            except Exception:
                pass

    # Fallback to mock
    if orders is None:
        mock = MockScenarios(asset=symbol)
        orders = mock.orders_status()

    html = render_orders_status_html(orders)
    await send_widget(html, "ORDERS_STATUS", symbol)

    # LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary(
            "ORDERS_STATUS",
            symbol,
            orders.__dict__ if hasattr(orders, "__dict__") else {},
        )
        if summary:
            await bus.send_message(summary)

    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_decision_trace(asset, profile: UserProfile = None, params: dict = None):
    """Show decision audit trace."""
    request_id, request_kind = _request_meta(params, "audit")
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    await send_request_state(
        "Collecting context",
        progress=30,
        request_kind=request_kind,
        request_id=request_id,
    )

    trace = None
    # Try LLM research
    if mcp.has_llm_research:
        await send_request_state(
            "AI building decision trace",
            progress=55,
            request_kind=request_kind,
            request_id=request_id,
        )
        from llm.research import WIDGET_SCHEMAS
        from widgets.html.decision_trace import DecisionTraceData, TraceSignal

        raw = await mcp._llm_research.generate_widget_data(
            "DECISION_TRACE",
            symbol,
            WIDGET_SCHEMAS["DECISION_TRACE"],
            f"Generate a realistic decision audit trace for {symbol}. "
            "Show what signals an AI trading agent would use to make a decision.",
        )
        if raw:
            try:
                signals = [TraceSignal(**s) for s in raw.get("signals", [])]
                trace = DecisionTraceData(
                    asset=raw.get("asset", symbol),
                    decision=raw.get("decision", "HOLD"),
                    confidence=raw.get("confidence", 50),
                    signals=signals,
                    critical_factors=raw.get("critical_factors", []),
                    risk_flags=raw.get("risk_flags", []),
                    plan_id=raw.get("plan_id", ""),
                )
            except Exception:
                pass

    # Fallback to mock
    if trace is None:
        mock = MockScenarios(asset=symbol)
        trace = mock.decision_trace()

    trace = validate_widget_payload("DECISION_TRACE", trace)
    html = render_decision_trace_html(trace)
    await send_widget(html, "DECISION_TRACE", symbol)

    # Generate LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary("DECISION_TRACE", symbol, trace.__dict__)
        if summary:
            await bus.send_message(summary)

    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_orders_status_template(asset: Asset, profile: UserProfile, params: dict):
    """Template adapter: orders status."""
    await handle_orders_status(asset, profile, params)


async def handle_position_management(asset: Asset, profile: UserProfile, params: dict):
    """Template: position management — show status + actions."""
    request_id, request_kind = _request_meta(params, "status")
    from chat.services.summary_service import handle_status

    await handle_status({"__request_id": request_id, "__request_kind": request_kind})


async def handle_level_monitoring(asset: Asset, profile: UserProfile, params: dict):
    """Template: level monitoring / alerts."""
    request_id, request_kind = _request_meta(params, "analyze")
    await send_request_state(
        "Collecting context",
        progress=25,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await bus.send_step_output("Levels", f"Fetching key levels for {asset.symbol}...")
    card = await mcp.get_levels(asset.symbol)

    html = render_levels_html(card)
    await send_request_state(
        "Building levels widget",
        progress=78,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await send_widget(html, "LEVELS", asset.symbol)
    await bus.send_message("Level alert system — coming in next release.")
    await send_request_state(
        "Done",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )


async def handle_decision_audit_template(asset: Asset, profile: UserProfile, params: dict):
    """Template adapter: decision audit."""
    await handle_decision_trace(asset, profile, params)

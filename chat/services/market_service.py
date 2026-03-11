"""Market analysis handlers — sentiment, whales, token safety, narrative, BTC analysis.

Phase 8: Wrapped with ``handler_span`` for structured observability.
"""

from __future__ import annotations

from chat.handlers.constants import STAGE_LABELS
from chat.handlers.state_emitters import (
    WidgetBatch,
    _request_meta,
    send_request_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.requests.context import handler_span
from runtime.session.state import mcp
from chat.widget_contracts import validate_widget_payload
from logging_config import get_logger
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_btc_analysis_html,
    render_market_mood_html,
    render_narrative_pulse_html,
    render_token_onchain_html,
    render_whale_tracker_html,
)

logger = get_logger(__name__)


async def handle_sentiment(asset: Asset, profile: UserProfile, params: dict):
    """Template: sentiment / market mood."""
    async with handler_span("sentiment", asset, params, fallback_kind="sentiment") as ctx:
        token = params.get("token", asset.symbol).upper()
        await send_request_state(
            STAGE_LABELS["collecting"],
            progress=10,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=token,
        )

        await bus.send_step_output("Market Mood", f"Fetching sentiment for {token}...")
        card = await mcp.get_market_mood(token)

        await send_request_state(
            STAGE_LABELS["building_mood"],
            progress=60,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=token,
        )
        html = render_market_mood_html(card)
        await send_request_state(
            "Building mood widget",
            progress=75,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=token,
        )
        await send_widget(html, "MARKET_MOOD", token)

        # LLM summary
        if mcp.has_llm_research:
            summary = await mcp.generate_summary("MARKET_MOOD", token, card.model_dump())
            if summary:
                await bus.send_message(summary)

        await send_request_state(
            "Market mood ready",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=token,
        )


async def handle_whale_tracker(asset: Asset, profile: UserProfile, params: dict):
    """Template: whale tracker."""
    async with handler_span("whale_tracker", asset, params, fallback_kind="whale_tracker") as ctx:
        await send_request_state(
            STAGE_LABELS["collecting"],
            progress=10,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )

        await bus.send_step_output("Whale Tracker", f"Tracking whales for {asset.symbol}...")
        card = await mcp.get_whale_tracker(asset.symbol)

        await send_request_state(
            STAGE_LABELS["building_whales"],
            progress=60,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        html = render_whale_tracker_html(card)
        await send_request_state(
            "Building whale widget",
            progress=75,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        await send_widget(html, "WHALE_TRACKER", asset.symbol)

        # LLM summary
        if mcp.has_llm_research:
            summary = await mcp.generate_summary("WHALE_TRACKER", asset.symbol, card.model_dump())
            if summary:
                await bus.send_message(summary)

        await send_request_state(
            "Whale tracker ready",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )


async def handle_token_safety(asset: Asset, profile: UserProfile, params: dict):
    """Template: is $TOKEN safe?"""
    async with handler_span("token_safety", asset, params, fallback_kind="token_safety") as ctx:
        token = params.get("token", asset.symbol).upper()
        await send_request_state(
            STAGE_LABELS["collecting"],
            progress=10,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=token,
        )

        await bus.send_step_output("Token Onchain", f"Running on-chain analysis for {token}...")
        card = await mcp.get_token_onchain(token)

        await send_request_state(
            STAGE_LABELS["checking_safety"],
            progress=60,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=token,
        )

        batch = WidgetBatch()
        html = render_token_onchain_html(card)
        await send_request_state(
            "Building safety widget",
            progress=74,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=token,
        )
        batch.add_widget(html, "TOKEN_ONCHAIN", token)

        actions: list[dict] = []
        if card.safety_score >= 70:
            batch.add_note(
                f"Safety score: **{card.safety_score}/100** — looks reasonable. "
                f"Want a trade setup for {token}?"
            )
            actions = [
                {
                    "name": "quick_action",
                    "label": "Generate Setup",
                    "payload": {"value": "daily_alpha"},
                }
            ]
        elif card.safety_score < 50:
            batch.add_note(
                f"Safety score: **{card.safety_score}/100** — proceed with caution. "
                "Multiple risk flags detected."
            )

        # LLM summary
        if mcp.has_llm_research:
            summary = await mcp.generate_summary("TOKEN_ONCHAIN", token, card.model_dump())
            if summary:
                batch.add_note(summary)

        await batch.send(actions=actions)
        await send_request_state(
            "Token safety ready",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=token,
        )


async def handle_narrative(asset: Asset, profile: UserProfile, params: dict):
    """Template: narrative pulse."""
    async with handler_span("narrative", asset, params, fallback_kind="narrative") as ctx:
        await send_request_state(
            STAGE_LABELS["collecting"],
            progress=10,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )

        await bus.send_step_output("Narrative Pulse", "Scanning narratives...")
        card = await mcp.get_narrative_pulse()

        await send_request_state(
            "Building narrative pulse",
            progress=60,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        html = render_narrative_pulse_html(card)
        await send_request_state(
            "Building narrative widget",
            progress=80,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        await send_widget(html, "NARRATIVE_PULSE")

        # LLM summary
        if mcp.has_llm_research:
            summary = await mcp.generate_summary("NARRATIVE_PULSE", asset.symbol, card.model_dump())
            if summary:
                await bus.send_message(summary)

        await send_request_state(
            "Narrative pulse ready",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )


async def handle_btc_analysis(asset: Asset, profile: UserProfile, params: dict):
    """Template: comprehensive asset analysis."""
    async with handler_span("btc_analysis", asset, params, fallback_kind="analyze") as ctx:
        symbol = asset.symbol if isinstance(asset, Asset) else asset
        await send_request_state(
            STAGE_LABELS["collecting"],
            progress=10,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=symbol,
        )

        await bus.send_step_output(
            f"{symbol} Analysis", f"Building comprehensive analysis for {symbol}..."
        )
        card = await mcp.get_btc_analysis(symbol)

        await send_request_state(
            STAGE_LABELS["preparing_analysis"],
            progress=60,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=symbol,
        )
        html = render_btc_analysis_html(card)
        await send_request_state(
            "Building analysis widget",
            progress=78,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=symbol,
        )
        await send_widget(html, "BTC_ANALYSIS", symbol)

        # LLM summary
        if mcp.has_llm_research:
            summary = await mcp.generate_summary("BTC_ANALYSIS", symbol, card.model_dump())
            if summary:
                await bus.send_message(summary)

        await send_request_state(
            "Analysis ready",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=symbol,
        )

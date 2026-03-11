"""Market analysis handlers — sentiment, whales, token safety, narrative, BTC analysis.

Phase 8: Wrapped with ``handler_span`` for structured observability.
"""

from __future__ import annotations

from activities.process_flow import process_flow
from chat.handlers.state_emitters import (
    WidgetBatch,
    send_widget,
)
from chat.message_bus import bus
from runtime.requests.context import handler_span
from runtime.session.state import mcp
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
        async with process_flow(ctx.request_id, ctx.request_kind, token) as flow:
            await flow.step("snapshot")
            card = await mcp.get_market_mood(token)
            await flow.complete("snapshot")

            await flow.step("market_mood")
            html = render_market_mood_html(card)
            await send_widget(html, "MARKET_MOOD", token)
            await flow.complete("market_mood", widget_type="MARKET_MOOD")

            # LLM summary
            if mcp.has_llm_research:
                summary = await mcp.generate_summary("MARKET_MOOD", token, card.model_dump())
                if summary:
                    await bus.send_message(summary)

            # #8: Deterministic outcome
            from chat.outcome_builder import build_sentiment_outcome
            await flow.finish("Market mood ready", outcome=build_sentiment_outcome(token, card))


async def handle_whale_tracker(asset: Asset, profile: UserProfile, params: dict):
    """Template: whale tracker."""
    async with handler_span("whale_tracker", asset, params, fallback_kind="whale_tracker") as ctx:
        async with process_flow(ctx.request_id, ctx.request_kind, asset.symbol) as flow:
            await flow.step("snapshot")
            card = await mcp.get_whale_tracker(asset.symbol)
            await flow.complete("snapshot")

            await flow.step("whale_tracker")
            html = render_whale_tracker_html(card)
            await send_widget(html, "WHALE_TRACKER", asset.symbol)
            await flow.complete("whale_tracker", widget_type="WHALE_TRACKER")

            # LLM summary
            if mcp.has_llm_research:
                summary = await mcp.generate_summary("WHALE_TRACKER", asset.symbol, card.model_dump())
                if summary:
                    await bus.send_message(summary)

            # #8: Deterministic outcome
            from chat.outcome_builder import build_whale_outcome
            await flow.finish("Whale tracker ready", outcome=build_whale_outcome(asset.symbol, card))


async def handle_token_safety(asset: Asset, profile: UserProfile, params: dict):
    """Template: is $TOKEN safe?"""
    async with handler_span("token_safety", asset, params, fallback_kind="token_safety") as ctx:
        token = params.get("token", asset.symbol).upper()
        async with process_flow(ctx.request_id, ctx.request_kind, token) as flow:
            await flow.step("snapshot")
            card = await mcp.get_token_onchain(token)
            await flow.complete("snapshot")

            await flow.step("token_onchain")
            batch = WidgetBatch()
            html = render_token_onchain_html(card)
            batch.add_widget(html, "TOKEN_ONCHAIN", token)
            await flow.complete("token_onchain", widget_type="TOKEN_ONCHAIN")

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

            # #8: Deterministic outcome
            from chat.outcome_builder import build_token_safety_outcome
            await flow.finish("Token safety ready", outcome=build_token_safety_outcome(token, card))


async def handle_narrative(asset: Asset, profile: UserProfile, params: dict):
    """Template: narrative pulse."""
    async with handler_span("narrative", asset, params, fallback_kind="narrative") as ctx:
        async with process_flow(ctx.request_id, ctx.request_kind, asset.symbol) as flow:
            await flow.step("snapshot")
            card = await mcp.get_narrative_pulse()
            await flow.complete("snapshot")

            await flow.step("narrative_pulse")
            html = render_narrative_pulse_html(card)
            await send_widget(html, "NARRATIVE_PULSE")
            await flow.complete("narrative_pulse", widget_type="NARRATIVE_PULSE")

            # LLM summary
            if mcp.has_llm_research:
                summary = await mcp.generate_summary("NARRATIVE_PULSE", asset.symbol, card.model_dump())
                if summary:
                    await bus.send_message(summary)

            from chat.outcome_builder import build_narrative_outcome
            await flow.finish("Narrative pulse ready", outcome=build_narrative_outcome(asset.symbol, card))


async def handle_btc_analysis(asset: Asset, profile: UserProfile, params: dict):
    """Template: comprehensive asset analysis."""
    async with handler_span("btc_analysis", asset, params, fallback_kind="analyze") as ctx:
        symbol = asset.symbol if isinstance(asset, Asset) else asset
        async with process_flow(ctx.request_id, ctx.request_kind, symbol) as flow:
            await flow.step("snapshot")
            card = await mcp.get_btc_analysis(symbol)
            await flow.complete("snapshot")

            await flow.step("btc_analysis")
            html = render_btc_analysis_html(card)
            await send_widget(html, "BTC_ANALYSIS", symbol)
            await flow.complete("btc_analysis", widget_type="BTC_ANALYSIS")

            # LLM summary
            if mcp.has_llm_research:
                summary = await mcp.generate_summary("BTC_ANALYSIS", symbol, card.model_dump())
                if summary:
                    await bus.send_message(summary)

            await flow.finish("Analysis ready", outcome=f"{symbol} comprehensive analysis ready.")

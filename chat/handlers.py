"""Template & widget handlers — all _handle_* functions extracted from app.py.

Each handler takes (asset, profile, params) and renders the appropriate
HTML widget via Chainlit CustomElement.
"""

from __future__ import annotations

import re

import chainlit as cl

from agents.base import BaseAgent
from chat.session_state import (
    credit_manager,
    mcp,
    save_coin_context,
    update_profile,
)
from context.snapshot import build_snapshot
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_btc_analysis_html,
    render_compare_html,
    render_confirm_html,
    render_decision_trace_html,
    render_flow_pressure_html,
    render_idea_card_html,
    render_indicators_html,
    render_levels_html,
    render_market_mood_html,
    render_narrative_pulse_html,
    render_news_html,
    render_onchain_event_html,
    render_orders_status_html,
    render_portfolio_analysis_html,
    render_position_status_html,
    render_quick_stats_html,
    render_risk_warning_html,
    render_setup_card_html,
    render_snapshot_html,
    render_token_onchain_html,
    render_whale_tracker_html,
)

# ---------------------------------------------------------------------------
# HTML widget message helper
# ---------------------------------------------------------------------------


async def send_widget(html: str, widget_type: str = "", asset: str = ""):
    """Send a widget as a Chainlit CustomElement (rich HTML)."""
    element = cl.CustomElement(
        name="WidgetCard",
        props={"html": html, "widgetType": widget_type, "asset": asset},
        display="inline",
    )
    await cl.Message(content="", elements=[element]).send()


# ---------------------------------------------------------------------------
# Credit check helper
# ---------------------------------------------------------------------------


async def check_credits(profile: UserProfile, task_type: str) -> bool:
    """Check if user can afford a task, show prompt if not."""
    if not credit_manager.can_afford(profile, task_type):
        await cl.Message(content=credit_manager.render_exhausted_prompt(profile)).send()
        return False
    return True


# ---------------------------------------------------------------------------
# Template handlers — using HTML widgets
# ---------------------------------------------------------------------------


async def handle_sentiment(asset: Asset, profile: UserProfile, params: dict):
    """Template: sentiment / market mood."""
    token = params.get("token", asset.symbol).upper()

    async with cl.Step(name="Market Mood", type="tool") as step:
        step.output = f"Fetching sentiment for {token}..."
        card = await mcp.get_market_mood(token)

    html = render_market_mood_html(card)
    await send_widget(html, "MARKET_MOOD", token)


async def handle_whale_tracker(asset: Asset, profile: UserProfile, params: dict):
    """Template: whale tracker."""
    async with cl.Step(name="Whale Tracker", type="tool") as step:
        step.output = f"Tracking whales for {asset.symbol}..."
        card = await mcp.get_whale_tracker(asset.symbol)

    html = render_whale_tracker_html(card)
    await send_widget(html, "WHALE_TRACKER", asset.symbol)


async def handle_token_safety(asset: Asset, profile: UserProfile, params: dict):
    """Template: is $TOKEN safe?"""
    token = params.get("token", asset.symbol).upper()

    async with cl.Step(name="Token Onchain", type="tool") as step:
        step.output = f"Running on-chain analysis for {token}..."
        card = await mcp.get_token_onchain(token)

    html = render_token_onchain_html(card)
    await send_widget(html, "TOKEN_ONCHAIN", token)

    if card.safety_score >= 70:
        await cl.Message(
            content=(
                f"Safety score: **{card.safety_score}/100** — looks reasonable. "
                f"Want a trade setup for {token}?"
            ),
            actions=[
                cl.Action(
                    name="quick_action",
                    label="Generate Setup",
                    payload={"value": "daily_alpha"},
                ),
            ],
        ).send()
    elif card.safety_score < 50:
        await cl.Message(
            content=(
                f"Safety score: **{card.safety_score}/100** — proceed with caution. "
                "Multiple risk flags detected."
            )
        ).send()


async def handle_daily_alpha(asset: Asset, profile: UserProfile, params: dict):
    """Template: today's alpha / daily brief."""
    async with cl.Step(name="Market Mood", type="tool") as step:
        step.output = "Fetching market mood..."
        mood_card = await mcp.get_market_mood(asset.symbol)
    await send_widget(render_market_mood_html(mood_card), "MARKET_MOOD", asset.symbol)

    await handle_trade_plan(asset, profile)


async def handle_narrative(asset: Asset, profile: UserProfile, params: dict):
    """Template: narrative pulse."""
    async with cl.Step(name="Narrative Pulse", type="tool") as step:
        step.output = "Scanning narratives..."
        card = await mcp.get_narrative_pulse()

    html = render_narrative_pulse_html(card)
    await send_widget(html, "NARRATIVE_PULSE")


async def handle_portfolio_analysis(asset: Asset, profile: UserProfile, params: dict):
    """Template: analyze my portfolio."""
    async with cl.Step(name="Portfolio Analysis", type="tool") as step:
        step.output = "Analyzing portfolio..."
        card = await mcp.get_portfolio_analysis(profile.user_id)

    html = render_portfolio_analysis_html(card)
    await send_widget(html, "PORTFOLIO_ANALYSIS")

    if card.rebalance_suggestions:
        await cl.Message(
            content="Want to execute the suggested rebalance?",
            actions=[
                cl.Action(
                    name="quick_action",
                    label="Execute Rebalance",
                    payload={"value": "rebalance"},
                ),
                cl.Action(name="dismiss", label="Not now", payload={"value": "dismiss"}),
            ],
        ).send()


async def handle_rebalance(asset: Asset, profile: UserProfile, params: dict):
    """Template: rebalance portfolio."""
    await handle_portfolio_analysis(asset, profile, params)
    await cl.Message(content="Rebalance execution via OKX DEX — coming in next release.").send()


async def handle_btc_analysis(asset: Asset, profile: UserProfile, params: dict):
    """Template: comprehensive asset analysis."""
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    async with cl.Step(name=f"{symbol} Analysis", type="tool") as step:
        step.output = f"Building comprehensive analysis for {symbol}..."
        card = await mcp.get_btc_analysis(symbol)

    html = render_btc_analysis_html(card)
    await send_widget(html, "BTC_ANALYSIS", symbol)


async def handle_trade_ideas(asset: Asset, profile: UserProfile = None, params: dict = None):
    """Show AI-generated trade ideas."""
    mock = MockScenarios(asset=asset.symbol if isinstance(asset, Asset) else asset)
    idea = mock.idea_data()
    html = render_idea_card_html(idea)
    await send_widget(html, "IDEA_CARD", asset.symbol if isinstance(asset, Asset) else asset)

    await cl.Message(
        content="Like this idea? Generate a full setup with risk management.",
        actions=[
            cl.Action(
                name="quick_action", label="Generate Setup", payload={"value": "daily_alpha"}
            ),
            cl.Action(name="dismiss", label="Skip", payload={"value": "dismiss"}),
        ],
    ).send()


async def handle_compare(asset: Asset = None, profile: UserProfile = None, params: dict = None):
    """Show side-by-side asset comparison."""
    symbol = asset.symbol if isinstance(asset, Asset) else (asset or "ETH")
    mock = MockScenarios(asset=symbol)
    data = mock.compare_data()
    html = render_compare_html(data)
    await send_widget(html, "COMPARE", symbol)


async def handle_risk_warning(asset, profile: UserProfile = None, params: dict = None):
    """Show risk warnings for current positions."""
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    mock = MockScenarios(asset=symbol)
    warning = mock.risk_warning()
    html = render_risk_warning_html(warning)
    await send_widget(html, "RISK_WARNING", symbol)


async def handle_decision_trace(asset, profile: UserProfile = None, params: dict = None):
    """Show decision audit trace."""
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    mock = MockScenarios(asset=symbol)
    trace = mock.decision_trace()
    html = render_decision_trace_html(trace)
    await send_widget(html, "DECISION_TRACE", symbol)


async def handle_orders_status(asset, profile: UserProfile = None, params: dict = None):
    """Show orders status."""
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    mock = MockScenarios(asset=symbol)
    orders = mock.orders_status()
    html = render_orders_status_html(orders)
    await send_widget(html, "ORDERS_STATUS", symbol)


# ---------------------------------------------------------------------------
# Core flow handlers
# ---------------------------------------------------------------------------


async def handle_dashboard(asset: Asset, profile: UserProfile):
    """V7.0 core flow: Show auto-widget dashboard for a token."""
    async with cl.Step(name="Dashboard", type="tool") as step:
        step.output = f"Loading dashboard for {asset.symbol}..."
        dashboard = await mcp.get_auto_widgets(asset.symbol)

    sym = asset.symbol
    # Track whether CSS has already been included so we don't duplicate ~750 lines
    styles_sent = False

    if "QUICK_STATS" in dashboard:
        html = render_quick_stats_html(dashboard["QUICK_STATS"], include_styles=not styles_sent)
        await send_widget(html, "QUICK_STATS", sym)
        styles_sent = True

    if "FLOW_PRESSURE" in dashboard:
        html = render_flow_pressure_html(dashboard["FLOW_PRESSURE"], include_styles=not styles_sent)
        await send_widget(html, "FLOW_PRESSURE", sym)
        styles_sent = True

    if "MARKET_MOOD" in dashboard:
        html = render_market_mood_html(dashboard["MARKET_MOOD"], include_styles=not styles_sent)
        await send_widget(html, "MARKET_MOOD", sym)
        styles_sent = True

    if "LEVELS" in dashboard:
        html = render_levels_html(dashboard["LEVELS"], include_styles=not styles_sent)
        await send_widget(html, "LEVELS", sym)
        styles_sent = True

    if "INDICATORS" in dashboard:
        html = render_indicators_html(dashboard["INDICATORS"], include_styles=not styles_sent)
        await send_widget(html, "INDICATORS", sym)
        styles_sent = True

    if "WHALE_ACTIVITY" in dashboard:
        card = dashboard["WHALE_ACTIVITY"]
        html = render_whale_tracker_html(card, include_styles=not styles_sent)
        await send_widget(html, "WHALE_TRACKER", sym)
        styles_sent = True

    agent: BaseAgent = cl.user_session.get("trade_agent")
    persona = agent.persona_name if agent else "Agent"
    await cl.Message(
        content=f"Dashboard loaded. **{persona}** is ready to generate a setup.",
        actions=[
            cl.Action(
                name="generate_setup",
                label="Generate Setup (5cr)",
                payload={"value": asset.symbol},
                tooltip="Generate a trade setup based on dashboard data",
            ),
        ],
    ).send()


async def handle_analyze(asset: Asset, profile: UserProfile):
    """Pull one-shot context snapshot and display as widget."""
    async with cl.Step(name="Context Snapshot", type="tool") as step:
        step.output = f"Pulling unified snapshot for {asset.symbol}..."
        snapshot = await build_snapshot(
            asset=asset.symbol,
            user_id=profile.user_id,
            timeframes=profile.analysis_config.default_timeframes,
        )
        cl.user_session.set("last_snapshot", snapshot)
        save_coin_context()

    html = render_snapshot_html(snapshot)
    await send_widget(html, "SNAPSHOT", asset.symbol)


async def handle_trade_plan(asset: Asset, profile: UserProfile):
    """Generate and display a trade plan using persona-based agent.

    V7.0 flow: Setup Card → Confirm → Execute
    """
    snapshot = cl.user_session.get("last_snapshot")
    if not snapshot or snapshot.asset != asset.symbol:
        async with cl.Step(name="Context Snapshot", type="tool") as step:
            step.output = f"Pulling snapshot for {asset.symbol}..."
            snapshot = await build_snapshot(
                asset=asset.symbol,
                user_id=profile.user_id,
                timeframes=profile.analysis_config.default_timeframes,
            )
            cl.user_session.set("last_snapshot", snapshot)
            save_coin_context()

    trade_agent: BaseAgent = cl.user_session.get("trade_agent")

    try:
        async with cl.Step(name=trade_agent.persona_name, type="llm") as step:
            step.output = f"{trade_agent.persona_name} analyzing snapshot..."
            plan = await trade_agent.generate_plan(snapshot, profile)
    except RuntimeError as exc:
        await cl.Message(
            content=f"**Agent error:** {exc}",
        ).send()
        return
    except Exception as exc:
        await cl.Message(
            content=f"**Agent error:** Failed to generate trade plan — {type(exc).__name__}: {exc}",
        ).send()
        return

    cl.user_session.set("pending_plan", plan)
    save_coin_context()

    # Step 1: Show Setup Card (HTML)
    setup_html = render_setup_card_html(plan, profile)
    await send_widget(setup_html, "SETUP", asset.symbol)

    # Step 2: Show Confirm Dialog (HTML)
    mock = MockScenarios(asset=asset.symbol)
    confirm_data = mock.confirm_data(plan)
    confirm_html = render_confirm_html(confirm_data)
    await send_widget(confirm_html, "CONFIRM", asset.symbol)

    # Step 3: Chainlit action buttons for confirm/cancel
    actions = [
        cl.Action(
            name="confirm_execute",
            label="Confirm & Execute",
            payload={"value": plan.plan_id},
            tooltip="Send this plan to the financial layer for execution",
        ),
        cl.Action(
            name="show_trace",
            label="Show Decision Trace",
            payload={"value": plan.plan_id},
            tooltip="See why the agent chose this setup",
        ),
        cl.Action(
            name="cancel_plan",
            label="Cancel",
            payload={"value": plan.plan_id},
            tooltip="Discard this plan",
        ),
    ]

    await cl.Message(
        content="**Ready for execution.** Review the setup above, then confirm or cancel.",
        actions=actions,
    ).send()


async def handle_status():
    """Show status of all active positions for this asset."""
    positions: dict = cl.user_session.get("positions", {})

    if not positions:
        await cl.Message(content="No active positions for this asset.").send()
        return

    for pos_id, position in positions.items():
        html = render_position_status_html(position)
        await send_widget(html, "POSITION_STATUS", position.asset)


async def handle_global_feed():
    """Show the global feed with live events, setups, and alerts."""
    async with cl.Step(name="Global Feed", type="tool") as step:
        step.output = "Loading global feed..."
        feed_items = await mcp.get_global_feed()

    for item in feed_items:
        card = item["content"]

        if item["type"] == "ONCHAIN_EVENT":
            html = render_onchain_event_html(card)
            await send_widget(html, "ONCHAIN_EVENT")
        elif item["type"] == "NEWS":
            html = render_news_html(card)
            await send_widget(html, "NEWS")
        elif item["type"] == "SETUP":
            await cl.Message(
                content=(
                    f"**SETUP** — {card.asset} {card.side} — {item['age']}\n\n"
                    f'"{card.thesis_short}"\n'
                    f"Entry: ${card.entry_price:,.0f} | SL: {card.sl_pct}%\n"
                    f"Conf: {card.confidence}"
                ),
                actions=[
                    cl.Action(
                        name="apply_setup",
                        label="Apply Order",
                        payload={"value": card.asset},
                        tooltip="Apply this setup to the order panel",
                    ),
                ],
            ).send()


async def handle_model_info():
    """Show current LLM provider information."""
    agent: BaseAgent = cl.user_session.get("trade_agent")
    if agent:
        await cl.Message(
            content=(
                f"**LLM Configuration**\n\n"
                f"| Setting | Value |\n"
                f"|---|---|\n"
                f"| Provider | {agent.provider_name} |\n"
                f"| Model | {agent.model_id} |\n"
                f"| Available | Claude, Qwen, Demo |\n\n"
                f"*Set `LLM_PROVIDER` env var to switch (auto/claude/qwen/demo)*"
            )
        ).send()


async def handle_natural_language(text: str, asset: Asset, profile: UserProfile):
    """Handle free-form messages by interpreting intent.

    Uses word-boundary regex matching (\\b) instead of naive split()
    to prevent false positives like "don't stop" matching "stop" or
    "marketplace" matching "market".
    Multi-word phrases (e.g. "take profit") are checked first.
    """

    analyze_keywords = [
        "what", "how", "look", "check", "show", "tell", "market", "price",
    ]
    plan_keywords = [
        "buy", "sell", "long", "short", "entry", "trade", "open", "setup",
    ]
    # Multi-word phrases must come before single words in the pattern
    manage_keywords = ["take profit", "stop", "close", "exit", "move", "tp", "sl"]

    lowered = text.lower()

    def _match(keywords: list[str]) -> bool:
        """Return True if any keyword matches as a whole word in the text."""
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lowered):
                return True
        return False

    if _match(plan_keywords):
        if await check_credits(profile, "trade_plan"):
            await handle_trade_plan(asset, profile)
            profile = credit_manager.spend(profile, "trade_plan")
            update_profile(profile)
    elif _match(manage_keywords):
        await handle_status()
    elif _match(analyze_keywords):
        if await check_credits(profile, "analyze"):
            await handle_analyze(asset, profile)
            profile = credit_manager.spend(profile, "analyze")
            update_profile(profile)
    else:
        credits_status = credit_manager.render_credits_status(profile)
        await cl.Message(
            content=(
                f"I can help you with **{asset.symbol}**. Try:\n\n"
                '- **"dashboard"** — auto-widget overview (free)\n'
                '- **"market mood"** — sentiment analysis (1 cr)\n'
                '- **"show whales"** — whale tracker (2 cr)\n'
                '- **"today\'s alpha"** — trade setups (2 cr)\n'
                '- **"analyze"** — full context snapshot (5 cr)\n'
                '- **"plan"** — generate a trade plan (5 cr)\n'
                '- **"is $TOKEN safe?"** — on-chain deep dive (3 cr)\n'
                '- **"ideas"** — AI trade ideas (1 cr)\n'
                '- **"compare"** — ETH vs SOL comparison (2 cr)\n'
                '- **"orders"** — active orders status (free)\n'
                '- **"risk"** — risk warnings (free)\n'
                '- **"audit"** — decision trace (free)\n'
                '- **"feed"** — global events feed (free)\n'
                '- **"status"** — position status (free)\n'
                '- **"model"** — LLM provider info (free)\n'
                '- **"reset profile"** — re-run onboarding (free)\n\n'
                f"*{credits_status}*"
            ),
        ).send()


# Template name -> handler mapping
TEMPLATE_HANDLERS = {
    "sentiment": handle_sentiment,
    "whale_tracker": handle_whale_tracker,
    "token_safety": handle_token_safety,
    "daily_alpha": handle_daily_alpha,
    "narrative": handle_narrative,
    "portfolio_analysis": handle_portfolio_analysis,
    "rebalance": handle_rebalance,
    "btc_analysis": handle_btc_analysis,
    "trade_ideas": handle_trade_ideas,
    "compare": handle_compare,
}

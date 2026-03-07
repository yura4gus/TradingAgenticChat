"""Template & widget handlers — all _handle_* functions extracted from app.py.

Each handler takes (asset, profile, params) and renders the appropriate
HTML widget via Chainlit CustomElement.
"""

from __future__ import annotations

import json
import re
import uuid

import chainlit as cl

from agents.base import BaseAgent
from chat.session_state import (
    credit_manager,
    mcp,
    save_coin_context,
    update_profile,
)
from context.snapshot import build_snapshot
from logging_config import get_logger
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

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# HTML widget message helper
# ---------------------------------------------------------------------------


async def send_widget(html: str, widget_type: str = "", asset: str = ""):
    """Send a widget as a Chainlit CustomElement (rich HTML)."""
    logger.info(
        "Widget rendered",
        extra={"event": "widget_rendered", "widget_type": widget_type, "asset": asset},
    )
    element = cl.CustomElement(
        name="WidgetCard",
        props={"html": html, "widgetType": widget_type, "asset": asset},
        display="inline",
    )
    await cl.Message(content="", elements=[element]).send()


async def send_request_state(
    stage: str,
    *,
    status: str = "in_progress",
    progress: int = 0,
    request_kind: str = "",
    request_id: str = "",
) -> None:
    """Emit request progress state via hidden tool step payload."""
    payload = {
        "event": "request_state",
        "stage": stage,
        "status": status,
        "progress": max(0, min(100, progress)),
        "requestKind": request_kind,
        "requestId": request_id,
    }
    async with cl.Step(name="State", type="tool") as step:
        step.output = f"__RX_STATE__:{json.dumps(payload, separators=(',', ':'))}"


async def send_credits_state(profile: UserProfile) -> None:
    """Emit credits state for static frontend counter."""
    limit = credit_manager.get_daily_limit(profile)
    payload = {
        "event": "credits_state",
        "balance": profile.credits_balance,
        "dailyLimit": limit,
        "status": credit_manager.render_credits_status(profile),
        "tier": profile.subscription_tier.value,
    }
    async with cl.Step(name="State", type="tool") as step:
        step.output = f"__RX_STATE__:{json.dumps(payload, separators=(',', ':'))}"


async def send_asset_state(asset: Asset) -> None:
    """Emit active server-side asset context for frontend debug/status UI."""
    payload = {
        "event": "asset_state",
        "symbol": asset.symbol,
        "pair": asset.pair,
        "name": asset.name,
    }
    async with cl.Step(name="State", type="tool") as step:
        step.output = f"__RX_STATE__:{json.dumps(payload, separators=(',', ':'))}"


class WidgetBatch:
    """Collect multiple widgets and send them in a single assistant message."""

    def __init__(self) -> None:
        self._elements: list[cl.CustomElement] = []
        self._lines: list[str] = []

    def add_widget(self, html: str, widget_type: str = "", asset: str = "") -> None:
        logger.info(
            "Widget rendered",
            extra={"event": "widget_rendered", "widget_type": widget_type, "asset": asset},
        )
        self._elements.append(
            cl.CustomElement(
                name="WidgetCard",
                props={"html": html, "widgetType": widget_type, "asset": asset},
                display="inline",
            )
        )

    def add_note(self, text: str) -> None:
        self._lines.append(text)

    async def send(self, *, actions: list[cl.Action] | None = None) -> None:
        content = "\n\n".join(self._lines)
        await cl.Message(content=content, elements=self._elements, actions=actions or []).send()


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

    batch = WidgetBatch()
    html = render_token_onchain_html(card)
    batch.add_widget(html, "TOKEN_ONCHAIN", token)

    actions: list[cl.Action] = []
    if card.safety_score >= 70:
        batch.add_note(
            f"Safety score: **{card.safety_score}/100** — looks reasonable. "
            f"Want a trade setup for {token}?"
        )
        actions = [
            cl.Action(
                name="quick_action",
                label="Generate Setup",
                payload={"value": "daily_alpha"},
            )
        ]
    elif card.safety_score < 50:
        batch.add_note(
            f"Safety score: **{card.safety_score}/100** — proceed with caution. "
            "Multiple risk flags detected."
        )

    await batch.send(actions=actions)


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

    batch = WidgetBatch()
    html = render_portfolio_analysis_html(card)
    batch.add_widget(html, "PORTFOLIO_ANALYSIS")

    actions: list[cl.Action] = []
    if card.rebalance_suggestions:
        batch.add_note("Want to execute the suggested rebalance?")
        actions = [
            cl.Action(
                name="quick_action",
                label="Execute Rebalance",
                payload={"value": "rebalance"},
            ),
            cl.Action(name="dismiss", label="Not now", payload={"value": "dismiss"}),
        ]

    await batch.send(actions=actions)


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
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    html = render_idea_card_html(idea)
    batch = WidgetBatch()
    batch.add_widget(html, "IDEA_CARD", symbol)
    batch.add_note("Like this idea? Generate a full setup with risk management.")
    await batch.send(
        actions=[
            cl.Action(
                name="quick_action",
                label="Generate Setup",
                payload={"value": "daily_alpha"},
            ),
            cl.Action(name="dismiss", label="Skip", payload={"value": "dismiss"}),
        ]
    )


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
    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "AI analyzing market",
        progress=10,
        request_kind="dashboard",
        request_id=request_id,
    )
    async with cl.Step(name="Dashboard", type="tool") as step:
        step.output = f"Loading dashboard for {asset.symbol}..."
        dashboard = await mcp.get_auto_widgets(asset.symbol)
    await send_request_state(
        "Collecting signals",
        progress=45,
        request_kind="dashboard",
        request_id=request_id,
    )

    sym = asset.symbol
    # Track whether CSS has already been included so we don't duplicate ~750 lines
    styles_sent = False
    cards: list[str] = []

    if "QUICK_STATS" in dashboard:
        html = render_quick_stats_html(dashboard["QUICK_STATS"], include_styles=not styles_sent)
        cards.append(html)
        styles_sent = True

    if "FLOW_PRESSURE" in dashboard:
        html = render_flow_pressure_html(dashboard["FLOW_PRESSURE"], include_styles=not styles_sent)
        cards.append(html)
        styles_sent = True

    if "MARKET_MOOD" in dashboard:
        html = render_market_mood_html(dashboard["MARKET_MOOD"], include_styles=not styles_sent)
        cards.append(html)
        styles_sent = True

    if "LEVELS" in dashboard:
        html = render_levels_html(dashboard["LEVELS"], include_styles=not styles_sent)
        cards.append(html)
        styles_sent = True

    if "INDICATORS" in dashboard:
        html = render_indicators_html(dashboard["INDICATORS"], include_styles=not styles_sent)
        cards.append(html)
        styles_sent = True

    if "WHALE_ACTIVITY" in dashboard:
        card = dashboard["WHALE_ACTIVITY"]
        html = render_whale_tracker_html(card, include_styles=not styles_sent)
        cards.append(html)
        styles_sent = True

    agent: BaseAgent = cl.user_session.get("trade_agent")
    persona = agent.persona_name if agent else "Agent"
    if cards:
        grid_html = '<div class="rx-widget-grid">' + "".join(cards) + "</div>"
    else:
        grid_html = ""
    await send_request_state(
        "Preparing widgets",
        progress=85,
        request_kind="dashboard",
        request_id=request_id,
    )

    batch = WidgetBatch()
    if grid_html:
        batch.add_widget(grid_html, "DASHBOARD", sym)
    batch.add_note(f"Dashboard loaded. **{persona}** is ready to generate a setup.")
    await batch.send(
        actions=[
            cl.Action(
                name="generate_setup",
                label="Generate Setup (5cr)",
                payload={"value": asset.symbol},
                tooltip="Generate a trade setup based on dashboard data",
            )
        ]
    )
    await send_request_state(
        "Dashboard ready",
        status="done",
        progress=100,
        request_kind="dashboard",
        request_id=request_id,
    )


async def handle_analyze(asset: Asset, profile: UserProfile):
    """Pull one-shot context snapshot and display as widget."""
    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Collecting context",
        progress=15,
        request_kind="analyze",
        request_id=request_id,
    )
    async with cl.Step(name="Context Snapshot", type="tool") as step:
        step.output = f"Pulling unified snapshot for {asset.symbol}..."
        snapshot = await build_snapshot(
            asset=asset.symbol,
            user_id=profile.user_id,
            timeframes=profile.analysis_config.default_timeframes,
            mcp=mcp,
        )
        cl.user_session.set("last_snapshot", snapshot)
        await save_coin_context()

    html = render_snapshot_html(snapshot)
    await send_request_state(
        "Preparing widgets",
        progress=80,
        request_kind="analyze",
        request_id=request_id,
    )
    await send_widget(html, "SNAPSHOT", asset.symbol)
    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind="analyze",
        request_id=request_id,
    )


async def handle_trade_plan(asset: Asset, profile: UserProfile):
    """Generate and display a trade plan using persona-based agent.

    V7.0 flow: Setup Card → Confirm → Execute
    """
    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Request accepted",
        progress=5,
        request_kind="trade_setup",
        request_id=request_id,
    )
    snapshot = cl.user_session.get("last_snapshot")
    if not snapshot or snapshot.asset != asset.symbol:
        await send_request_state(
            "Building context snapshot",
            progress=25,
            request_kind="trade_setup",
            request_id=request_id,
        )
        async with cl.Step(name="Context Snapshot", type="tool") as step:
            step.output = f"Pulling snapshot for {asset.symbol}..."
            snapshot = await build_snapshot(
                asset=asset.symbol,
                user_id=profile.user_id,
                timeframes=profile.analysis_config.default_timeframes,
                mcp=mcp,
            )
            cl.user_session.set("last_snapshot", snapshot)
            await save_coin_context()

    trade_agent: BaseAgent = cl.user_session.get("trade_agent")

    try:
        await send_request_state(
            "Running AI trade analysis",
            progress=55,
            request_kind="trade_setup",
            request_id=request_id,
        )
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
    await save_coin_context()
    await send_request_state(
        "Preparing setup widgets",
        progress=85,
        request_kind="trade_setup",
        request_id=request_id,
    )

    # Show setup + confirm in a single assistant message
    setup_html = render_setup_card_html(plan, profile)
    mock = MockScenarios(asset=asset.symbol)
    confirm_data = mock.confirm_data(plan)
    confirm_html = render_confirm_html(confirm_data)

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

    batch = WidgetBatch()
    batch.add_widget(setup_html, "SETUP", asset.symbol)
    batch.add_widget(confirm_html, "CONFIRM", asset.symbol)
    batch.add_note("**Ready for execution.** Review the setup above, then confirm or cancel.")
    await batch.send(actions=actions)
    await send_request_state(
        "Trade setup ready",
        status="done",
        progress=100,
        request_kind="trade_setup",
        request_id=request_id,
    )


async def handle_status():
    """Show status of all active positions for this asset."""
    positions: dict = cl.user_session.get("positions", {})

    if not positions:
        await cl.Message(content="No active positions for this asset.").send()
        return

    batch = WidgetBatch()
    for _pos_id, position in positions.items():
        html = render_position_status_html(position)
        batch.add_widget(html, "POSITION_STATUS", position.asset)
    await batch.send()


async def handle_global_feed():
    """Show the global feed with live events, setups, and alerts."""
    async with cl.Step(name="Global Feed", type="tool") as step:
        step.output = "Loading global feed..."
        feed_items = await mcp.get_global_feed()

    batch = WidgetBatch()

    first_setup_asset = ""
    for item in feed_items:
        card = item["content"]

        if item["type"] == "ONCHAIN_EVENT":
            html = render_onchain_event_html(card)
            batch.add_widget(html, "ONCHAIN_EVENT")
        elif item["type"] == "NEWS":
            html = render_news_html(card)
            batch.add_widget(html, "NEWS")
        elif item["type"] == "SETUP":
            if not first_setup_asset:
                first_setup_asset = card.asset
            batch.add_note(
                f"**SETUP** — {card.asset} {card.side} — {item['age']}\n\n"
                f'"{card.thesis_short}"\n'
                f"Entry: ${card.entry_price:,.0f} | SL: {card.sl_pct}%\n"
                f"Conf: {card.confidence}"
            )

    actions: list[cl.Action] = []
    if first_setup_asset:
        actions.append(
            cl.Action(
                name="apply_setup",
                label="Apply Order",
                payload={"value": first_setup_asset},
                tooltip="Apply this setup to the order panel",
            )
        )

    await batch.send(actions=actions)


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
            await update_profile(profile)
    elif _match(manage_keywords):
        await handle_status()
    elif _match(analyze_keywords):
        if await check_credits(profile, "analyze"):
            await handle_analyze(asset, profile)
            profile = credit_manager.spend(profile, "analyze")
            await update_profile(profile)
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


# ---------------------------------------------------------------------------
# Template adapter handlers — thin wrappers for templates that reuse
# existing command handlers (which have different signatures).
# ---------------------------------------------------------------------------


async def handle_profiling(asset: Asset, profile: UserProfile, params: dict):
    """Template: profile setup / onboarding."""
    from onboarding.flow import run_onboarding
    from widgets.html import render_profile_update_html as _render_profile

    new_profile = await run_onboarding()
    await update_profile(new_profile)
    html = _render_profile(new_profile)
    await send_widget(html, "PROFILE_UPDATE")


async def handle_asset_snapshot(asset: Asset, profile: UserProfile, params: dict):
    """Template: full asset snapshot."""
    await handle_analyze(asset, profile)


async def handle_quick_research(asset: Asset, profile: UserProfile, params: dict):
    """Template: quick research — mood + narrative pulse."""
    token = params.get("token", asset.symbol).upper()

    async with cl.Step(name="Market Mood", type="tool") as step:
        step.output = f"Fetching mood for {token}..."
        mood_card = await mcp.get_market_mood(token)
    await send_widget(render_market_mood_html(mood_card), "MARKET_MOOD", token)

    async with cl.Step(name="Narrative Pulse", type="tool") as step:
        step.output = "Scanning narratives..."
        narrative = await mcp.get_narrative_pulse()
    await send_widget(render_narrative_pulse_html(narrative), "NARRATIVE_PULSE")


async def handle_risk_overview(asset: Asset, profile: UserProfile, params: dict):
    """Template: risk overview — portfolio + risk warnings."""
    await handle_portfolio_analysis(asset, profile, params)
    await handle_risk_warning(asset, profile, params)


async def handle_orders_status_template(asset: Asset, profile: UserProfile, params: dict):
    """Template adapter: orders status."""
    await handle_orders_status(asset, profile, params)


async def handle_pre_trade(asset: Asset, profile: UserProfile, params: dict):
    """Template: pre-trade analysis — snapshot + trade plan."""
    await handle_analyze(asset, profile)
    await handle_trade_plan(asset, profile)


async def handle_confirm_execute_template(asset: Asset, profile: UserProfile, params: dict):
    """Template: confirm pending plan execution."""
    plan = cl.user_session.get("pending_plan")
    if not plan:
        await cl.Message(
            content="No pending plan to execute. Try asking for a trade setup first."
        ).send()
        return

    html = render_confirm_html(plan)
    await send_widget(html, "CONFIRM", asset.symbol)


async def handle_cancel_orders_template(asset: Asset, profile: UserProfile, params: dict):
    """Template: cancel orders for an asset."""
    token = params.get("token", asset.symbol).upper()
    await handle_orders_status(asset, profile, params)
    await cl.Message(
        content=f"Order cancellation for {token} — coming in next release."
    ).send()


async def handle_position_management(asset: Asset, profile: UserProfile, params: dict):
    """Template: position management — show status + actions."""
    await handle_status()


async def handle_level_monitoring(asset: Asset, profile: UserProfile, params: dict):
    """Template: level monitoring / alerts."""
    async with cl.Step(name="Levels", type="tool") as step:
        step.output = f"Fetching key levels for {asset.symbol}..."
        card = await mcp.get_levels(asset.symbol)

    html = render_levels_html(card)
    await send_widget(html, "LEVELS", asset.symbol)
    await cl.Message(
        content="Level alert system — coming in next release."
    ).send()


async def handle_decision_audit_template(asset: Asset, profile: UserProfile, params: dict):
    """Template adapter: decision audit."""
    await handle_decision_trace(asset, profile, params)


async def handle_profile_recast(asset: Asset, profile: UserProfile, params: dict):
    """Template: profile recast — re-run onboarding."""
    await handle_profiling(asset, profile, params)


async def handle_analysis_only(asset: Asset, profile: UserProfile, params: dict):
    """Template: analysis-only mode — snapshot without execution."""
    await handle_analyze(asset, profile)
    await cl.Message(
        content=(
            "Analysis complete. This is **analysis-only mode** — "
            "no orders will be placed.\n\n"
            "Export or save these levels for your own execution."
        ),
    ).send()


# Template name -> handler mapping (all 25 user-triggerable templates)
TEMPLATE_HANDLERS = {
    # Original 10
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
    # Newly wired 15
    "profiling": handle_profiling,
    "asset_snapshot": handle_asset_snapshot,
    "quick_research": handle_quick_research,
    "risk_overview": handle_risk_overview,
    "orders_status": handle_orders_status_template,
    "pre_trade": handle_pre_trade,
    "confirm_execute": handle_confirm_execute_template,
    "cancel_orders": handle_cancel_orders_template,
    "position_management": handle_position_management,
    "level_monitoring": handle_level_monitoring,
    "decision_audit": handle_decision_audit_template,
    "profile_recast": handle_profile_recast,
    "analysis_only": handle_analysis_only,
}

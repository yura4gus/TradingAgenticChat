"""RateXAI Trading Chat — Main Chainlit Application (V7.0).

Architecture:
  Chat = control plane (analysis, plans, confirms, monitoring)
  Financial layer = execution + accounting
  MCP = single context bus feeding the agent

V7.0 Core Flow:
  Select Token → Auto-Widgets Dashboard → Setup Card → Confirm → Execute

Agent Personas (Phase 4):
  Scalper (2h-24h) | Day Trader (1-7d) | Swing (1-4w)
  Researcher (analysis-only) | Institutional (3-12mo)

LLM Providers:
  Claude (production) | Qwen (free/testing) | Demo (no API)

Chat panel states:
  - Welcome (new user) -> quick action cards
  - Dashboard -> auto-widget cards for selected token
  - Global feed -> live events, setups, alerts
  - Conversation -> user query -> widget responses
"""

from __future__ import annotations

import os

import chainlit as cl

from agents.base import BaseAgent
from agents.factory import create_agent
from agents.position_agent import PositionAgent
from context.snapshot import build_snapshot
from credits.manager import CreditManager
from execution.financial_layer import FinancialLayer
from llm.factory import create_llm_provider
from llm.provider import LLMProvider
from mcp_bus.orchestrator import MCPOrchestrator
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.user_profile import UserProfile
from onboarding.flow import run_onboarding
from templates.registry import TemplateRegistry

# HTML widget renderers (via Chainlit CustomElement)
from widgets.html import (
    render_market_mood_html,
    render_whale_tracker_html,
    render_token_onchain_html,
    render_narrative_pulse_html,
    render_portfolio_analysis_html,
    render_btc_analysis_html,
    render_quick_stats_html,
    render_flow_pressure_html,
    render_levels_html,
    render_indicators_html,
    render_setup_card_html,
    render_position_status_html,
    render_news_html,
    render_onchain_event_html,
    render_trade_receipt_html,
    render_risk_warning_html,
    render_compare_html,
    render_decision_trace_html,
    render_profile_update_html,
    render_orders_status_html,
    render_idea_card_html,
    render_confirm_html,
)

# Markdown-only widgets (no HTML counterpart)
from widgets import render_onboarding_summary, render_snapshot

# ---------------------------------------------------------------------------
# Known assets (in production: from market data service)
# ---------------------------------------------------------------------------

KNOWN_ASSETS: dict[str, Asset] = {
    "ETH": Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT"),
    "BNB": Asset(symbol="BNB", name="BNB", chain="bsc", pair="BNB/USDT"),
    "BTC": Asset(symbol="BTC", name="Bitcoin", chain="bitcoin", pair="BTC/USDT"),
    "SOL": Asset(symbol="SOL", name="Solana", chain="solana", pair="SOL/USDT"),
    "ARB": Asset(symbol="ARB", name="Arbitrum", chain="ethereum", pair="ARB/USDT"),
}

# Singletons
credit_manager = CreditManager()
template_registry = TemplateRegistry()
mcp = MCPOrchestrator()

# ---------------------------------------------------------------------------
# Persistent storage (survives tab switches; in production use a database)
# ---------------------------------------------------------------------------

# Global user profile — set once during onboarding, reused across all tabs
_global_profile: UserProfile | None = None

# Per-coin context — preserves state when switching between asset tabs
# Structure: { "ETH": {"positions": {}, "last_snapshot": ..., "pending_plan": ...}, ... }
_coin_contexts: dict[str, dict] = {}


def _save_coin_context(symbol: str | None = None) -> None:
    """Persist current session state for a coin.

    Called automatically after state mutations and before tab switches.
    If symbol is None, uses the current session asset.
    """
    if symbol is None:
        asset: Asset | None = cl.user_session.get("asset")
        if not asset:
            return
        symbol = asset.symbol
    _coin_contexts[symbol] = {
        "positions": cl.user_session.get("positions", {}),
        "last_snapshot": cl.user_session.get("last_snapshot"),
        "pending_plan": cl.user_session.get("pending_plan"),
    }


def _restore_coin_context(symbol: str) -> None:
    """Restore per-coin state from persistent storage into session."""
    ctx = _coin_contexts.get(symbol, {})
    cl.user_session.set("positions", ctx.get("positions", {}))
    cl.user_session.set("last_snapshot", ctx.get("last_snapshot"))
    cl.user_session.set("pending_plan", ctx.get("pending_plan"))


def _update_profile(profile: UserProfile) -> None:
    """Update profile in both session and persistent storage."""
    global _global_profile
    cl.user_session.set("profile", profile)
    _global_profile = profile

# ---------------------------------------------------------------------------
# Chat profiles — one per asset (tabs)
# ---------------------------------------------------------------------------


@cl.set_chat_profiles
async def chat_profiles():
    return [
        cl.ChatProfile(
            name=asset.symbol,
            markdown_description=f"{asset.name} ({asset.pair})",
        )
        for asset in KNOWN_ASSETS.values()
    ]


# ---------------------------------------------------------------------------
# LLM Provider initialization
# ---------------------------------------------------------------------------


def _create_llm() -> LLMProvider:
    """Create LLM provider from environment variables."""
    return create_llm_provider(
        provider_name=os.environ.get("LLM_PROVIDER", "auto"),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        qwen_api_key=os.environ.get("QWEN_API_KEY", "not-needed"),
        qwen_base_url=os.environ.get("QWEN_BASE_URL", ""),
        qwen_model=os.environ.get("QWEN_MODEL", "qwen3:8b"),
    )


# ---------------------------------------------------------------------------
# HTML widget message helper (via Chainlit CustomElement)
# ---------------------------------------------------------------------------


async def _send_widget(html: str, widget_type: str = "", asset: str = ""):
    """Send a widget as a Chainlit CustomElement (rich HTML).

    The WidgetCard JSX component (public/elements/WidgetCard.jsx) renders
    the pre-built HTML string via dangerouslySetInnerHTML.
    """
    element = cl.CustomElement(
        name="WidgetCard",
        props={"html": html, "widgetType": widget_type, "asset": asset},
        display="inline",
    )
    await cl.Message(content="", elements=[element]).send()


# ---------------------------------------------------------------------------
# Chat start — onboarding + welcome state
# ---------------------------------------------------------------------------


@cl.on_chat_start
async def on_chat_start():
    """Initialize chat session.

    Onboarding runs once and the profile persists across all asset tabs.
    Per-coin state (positions, snapshots, pending plans) is preserved
    when switching between tabs.
    """
    global _global_profile

    # Save context of the previously active coin (if any)
    prev_asset: Asset | None = cl.user_session.get("asset")
    if prev_asset and prev_asset.symbol in KNOWN_ASSETS:
        _save_coin_context(prev_asset.symbol)

    # Determine active asset from chat profile (tab)
    chat_profile = cl.user_session.get("chat_profile")
    asset_symbol = chat_profile if chat_profile in KNOWN_ASSETS else "ETH"
    asset = KNOWN_ASSETS[asset_symbol]

    cl.user_session.set("asset", asset)
    cl.user_session.set("chat_mode", "welcome")

    # Initialize LLM provider
    llm = _create_llm()
    cl.user_session.set("llm", llm)

    # Initialize services
    cl.user_session.set("position_agent", PositionAgent())
    cl.user_session.set(
        "financial_layer",
        FinancialLayer(
            base_url=os.environ.get("FINANCIAL_LAYER_URL", ""),
            api_key=os.environ.get("FINANCIAL_LAYER_API_KEY", ""),
        ),
    )

    # Restore per-coin context (positions, snapshots, pending plans)
    _restore_coin_context(asset_symbol)

    # Onboarding: run once, reuse across all tabs
    profile = _global_profile
    first_time = not profile

    if first_time:
        profile = await run_onboarding()

    _update_profile(profile)

    if first_time:
        # Show profile update HTML widget after first onboarding
        profile_html = render_profile_update_html(profile)
        await _send_widget(profile_html, "PROFILE_UPDATE")

    # Create persona-based agent from profile
    agent = create_agent(profile, llm=llm)
    cl.user_session.set("trade_agent", agent)

    # Show welcome state with quick actions
    await _show_welcome(asset, profile)


async def _show_welcome(asset: Asset, profile: UserProfile):
    """Show the welcome chat panel state with quick action cards."""

    credits_status = credit_manager.render_credits_status(profile)
    agent: BaseAgent = cl.user_session.get("trade_agent")
    persona = agent.persona_name if agent else "Agent"
    provider = agent.provider_name if agent else "demo"
    model = agent.model_id if agent else "none"

    await cl.Message(
        content=(
            f"## {asset.name} ({asset.pair})\n\n"
            f"Agent: **{persona}** ({agent.horizon if agent else ''})\n"
            f"Model: **{provider}** ({model})\n"
            f"Credits: {credits_status}\n\n"
            "**Quick Actions:**"
        ),
        actions=[
            cl.Action(name="show_dashboard", label="Dashboard",
                      payload={"value": asset.symbol},
                      tooltip="Auto-widget dashboard for this token"),
            cl.Action(name="quick_action", label="Market Mood (1cr)",
                      payload={"value": "sentiment"},
                      tooltip="Current market sentiment"),
            cl.Action(name="quick_action", label="Whale Moves (2cr)",
                      payload={"value": "whale_tracker"},
                      tooltip="Whale activity and flows"),
            cl.Action(name="quick_action", label="Trade Setup (2cr)",
                      payload={"value": "daily_alpha"},
                      tooltip="AI-generated trade setups"),
            cl.Action(name="quick_action", label="Full Analysis (5cr)",
                      payload={"value": "btc_analysis"},
                      tooltip="Comprehensive analysis report"),
            cl.Action(name="quick_action", label="Trade Ideas (1cr)",
                      payload={"value": "trade_ideas"},
                      tooltip="AI-generated trade ideas"),
            cl.Action(name="quick_action", label="Compare (2cr)",
                      payload={"value": "compare"},
                      tooltip="Side-by-side asset comparison"),
        ],
    ).send()


# ---------------------------------------------------------------------------
# Quick action callback
# ---------------------------------------------------------------------------


@cl.action_callback("show_dashboard")
async def on_show_dashboard(action: cl.Action):
    """V7.0: Show auto-widget dashboard for a token."""
    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")
    if profile and asset:
        await _handle_dashboard(asset, profile)


@cl.action_callback("quick_action")
async def on_quick_action(action: cl.Action):
    """Handle quick action button clicks from welcome state."""
    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")

    template = template_registry.get(action.payload.get("value", ""))
    if template:
        await _execute_template(template, {}, asset, profile)


# ---------------------------------------------------------------------------
# Message handler — main chat loop
# ---------------------------------------------------------------------------


@cl.on_message
async def on_message(message: cl.Message):
    """Handle user messages with template matching and credit checks."""

    text = message.content.strip()
    text_lower = text.lower()
    profile: UserProfile | None = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")

    if not profile:
        await cl.Message(content="Please complete onboarding first.").send()
        return

    cl.user_session.set("chat_mode", "conversation")

    # --- Command routing ---
    if text_lower in ("dashboard", "dash", "widgets", "overview"):
        await _handle_dashboard(asset, profile)
        return

    if text_lower in ("analyze", "analysis", "snapshot", "context"):
        if not await _check_credits(profile, "analyze"):
            return
        profile = credit_manager.spend(profile, "analyze")
        _update_profile(profile)
        await _handle_analyze(asset, profile)
        return

    if text_lower in ("plan", "trade", "trade plan", "setup"):
        if not await _check_credits(profile, "trade_plan"):
            return
        profile = credit_manager.spend(profile, "trade_plan")
        _update_profile(profile)
        await _handle_trade_plan(asset, profile)
        return

    if text_lower in ("status", "position", "positions"):
        await _handle_status()
        return

    if text_lower in ("orders", "order status"):
        await _handle_orders_status(asset)
        return

    if text_lower in ("settings", "profile", "config"):
        html = render_profile_update_html(profile)
        await _send_widget(html, "PROFILE_UPDATE")
        return

    if text_lower in ("reset profile", "re-onboard", "new profile", "reset settings"):
        profile = await run_onboarding()
        _update_profile(profile)
        agent = create_agent(profile, llm=cl.user_session.get("llm"))
        cl.user_session.set("trade_agent", agent)
        profile_html = render_profile_update_html(profile)
        await _send_widget(profile_html, "PROFILE_UPDATE")
        return

    if text_lower in ("feed", "global", "global feed"):
        await _handle_global_feed()
        return

    if text_lower in ("credits", "balance"):
        status = credit_manager.render_credits_status(profile)
        await cl.Message(content=f"**Credits:** {status}").send()
        return

    if text_lower in ("ideas", "trade ideas", "idea"):
        await _handle_trade_ideas(asset)
        return

    if text_lower in ("compare", "vs"):
        await _handle_compare()
        return

    if text_lower in ("risk", "risk warning", "warnings"):
        await _handle_risk_warning(asset)
        return

    if text_lower in ("audit", "trace", "decision"):
        await _handle_decision_trace(asset)
        return

    if text_lower in ("model", "llm", "provider"):
        await _handle_model_info()
        return

    # --- Template matching ---
    template, params = template_registry.match(text_lower)
    if template:
        if "token" in params:
            token = params["token"].upper()
            if token in KNOWN_ASSETS:
                asset = KNOWN_ASSETS[token]

        await _execute_template(template, params, asset, profile)
        return

    # --- Natural language fallback ---
    await _handle_natural_language(text_lower, asset, profile)


# ---------------------------------------------------------------------------
# Template executor
# ---------------------------------------------------------------------------


async def _execute_template(
    template, params: dict, asset: Asset, profile: UserProfile
):
    """Execute a use case template with credit checks and access control."""

    if template.requires_deposit and credit_manager.requires_deposit(
        profile, template.credit_cost
    ):
        await cl.Message(content=credit_manager.render_deposit_prompt()).send()
        return

    if not await _check_credits(profile, template.credit_cost):
        return

    profile = credit_manager.spend(profile, template.credit_cost)
    _update_profile(profile)

    handler = _TEMPLATE_HANDLERS.get(template.name)
    if handler:
        await handler(asset, profile, params)
    else:
        await cl.Message(
            content=f"Template `{template.name}` is not yet implemented."
        ).send()

    credits_left = credit_manager.render_credits_status(profile)
    await cl.Message(content=f"*{credits_left}*").send()

    if profile.credits_balance <= 5 and profile.credits_balance > 0:
        if profile.deposit_amount_usd < 100:
            await cl.Message(
                content=credit_manager.render_first_value_prompt(profile)
            ).send()
    elif profile.credits_balance <= 0:
        await cl.Message(
            content=credit_manager.render_exhausted_prompt(profile)
        ).send()


# ---------------------------------------------------------------------------
# Template handlers — using HTML widgets
# ---------------------------------------------------------------------------


async def _handle_sentiment(asset: Asset, profile: UserProfile, params: dict):
    """Template: sentiment / market mood."""
    token = params.get("token", asset.symbol).upper()

    async with cl.Step(name="Market Mood", type="tool") as step:
        step.output = f"Fetching sentiment for {token}..."
        card = await mcp.get_market_mood(token)

    html = render_market_mood_html(card)
    await _send_widget(html, "MARKET_MOOD", token)


async def _handle_whale_tracker(asset: Asset, profile: UserProfile, params: dict):
    """Template: whale tracker."""
    async with cl.Step(name="Whale Tracker", type="tool") as step:
        step.output = f"Tracking whales for {asset.symbol}..."
        card = await mcp.get_whale_tracker(asset.symbol)

    html = render_whale_tracker_html(card)
    await _send_widget(html, "WHALE_TRACKER", asset.symbol)


async def _handle_token_safety(asset: Asset, profile: UserProfile, params: dict):
    """Template: is $TOKEN safe?"""
    token = params.get("token", asset.symbol).upper()

    async with cl.Step(name="Token Onchain", type="tool") as step:
        step.output = f"Running on-chain analysis for {token}..."
        card = await mcp.get_token_onchain(token)

    html = render_token_onchain_html(card)
    await _send_widget(html, "TOKEN_ONCHAIN", token)

    if card.safety_score >= 70:
        await cl.Message(
            content=(
                f"Safety score: **{card.safety_score}/100** — looks reasonable. "
                f"Want a trade setup for {token}?"
            ),
            actions=[
                cl.Action(
                    name="quick_action", label="Generate Setup",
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


async def _handle_daily_alpha(asset: Asset, profile: UserProfile, params: dict):
    """Template: today's alpha / daily brief."""
    async with cl.Step(name="Market Mood", type="tool") as step:
        step.output = "Fetching market mood..."
        mood_card = await mcp.get_market_mood(asset.symbol)
    await _send_widget(render_market_mood_html(mood_card), "MARKET_MOOD", asset.symbol)

    await _handle_trade_plan(asset, profile)


async def _handle_narrative(asset: Asset, profile: UserProfile, params: dict):
    """Template: narrative pulse."""
    async with cl.Step(name="Narrative Pulse", type="tool") as step:
        step.output = "Scanning narratives..."
        card = await mcp.get_narrative_pulse()

    html = render_narrative_pulse_html(card)
    await _send_widget(html, "NARRATIVE_PULSE")


async def _handle_portfolio_analysis(
    asset: Asset, profile: UserProfile, params: dict
):
    """Template: analyze my portfolio."""
    async with cl.Step(name="Portfolio Analysis", type="tool") as step:
        step.output = "Analyzing portfolio..."
        card = await mcp.get_portfolio_analysis(profile.user_id)

    html = render_portfolio_analysis_html(card)
    await _send_widget(html, "PORTFOLIO_ANALYSIS")

    if card.rebalance_suggestions:
        await cl.Message(
            content="Want to execute the suggested rebalance?",
            actions=[
                cl.Action(
                    name="quick_action", label="Execute Rebalance",
                    payload={"value": "rebalance"},
                ),
                cl.Action(name="dismiss", label="Not now",
                          payload={"value": "dismiss"}),
            ],
        ).send()


async def _handle_rebalance(asset: Asset, profile: UserProfile, params: dict):
    """Template: rebalance portfolio."""
    await _handle_portfolio_analysis(asset, profile, params)
    await cl.Message(
        content="Rebalance execution via OKX DEX — coming in next release."
    ).send()


async def _handle_btc_analysis(asset: Asset, profile: UserProfile, params: dict):
    """Template: comprehensive BTC analysis."""
    async with cl.Step(name="BTC Analysis", type="tool") as step:
        step.output = "Building comprehensive analysis..."
        card = await mcp.get_btc_analysis()

    html = render_btc_analysis_html(card)
    await _send_widget(html, "BTC_ANALYSIS")


async def _handle_trade_ideas(asset: Asset, profile: UserProfile = None, params: dict = None):
    """Show AI-generated trade ideas."""
    mock = MockScenarios(asset=asset.symbol if isinstance(asset, Asset) else asset)
    idea = mock.idea_data()
    html = render_idea_card_html(idea)
    await _send_widget(html, "IDEA_CARD", asset.symbol if isinstance(asset, Asset) else asset)

    await cl.Message(
        content="Like this idea? Generate a full setup with risk management.",
        actions=[
            cl.Action(name="quick_action", label="Generate Setup",
                      payload={"value": "daily_alpha"}),
            cl.Action(name="dismiss", label="Skip",
                      payload={"value": "dismiss"}),
        ],
    ).send()


async def _handle_compare(asset: Asset = None, profile: UserProfile = None, params: dict = None):
    """Show side-by-side asset comparison."""
    mock = MockScenarios()
    data = mock.compare_data()
    html = render_compare_html(data)
    await _send_widget(html, "COMPARE")


async def _handle_risk_warning(asset, profile: UserProfile = None, params: dict = None):
    """Show risk warnings for current positions."""
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    mock = MockScenarios(asset=symbol)
    warning = mock.risk_warning()
    html = render_risk_warning_html(warning)
    await _send_widget(html, "RISK_WARNING", symbol)


async def _handle_decision_trace(asset, profile: UserProfile = None, params: dict = None):
    """Show decision audit trace."""
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    mock = MockScenarios(asset=symbol)
    trace = mock.decision_trace()
    html = render_decision_trace_html(trace)
    await _send_widget(html, "DECISION_TRACE", symbol)


async def _handle_orders_status(asset, profile: UserProfile = None, params: dict = None):
    """Show orders status."""
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    mock = MockScenarios(asset=symbol)
    orders = mock.orders_status()
    html = render_orders_status_html(orders)
    await _send_widget(html, "ORDERS_STATUS", symbol)


# Template name -> handler mapping
_TEMPLATE_HANDLERS = {
    "sentiment": _handle_sentiment,
    "whale_tracker": _handle_whale_tracker,
    "token_safety": _handle_token_safety,
    "daily_alpha": _handle_daily_alpha,
    "narrative": _handle_narrative,
    "portfolio_analysis": _handle_portfolio_analysis,
    "rebalance": _handle_rebalance,
    "btc_analysis": _handle_btc_analysis,
    "trade_ideas": _handle_trade_ideas,
    "compare": _handle_compare,
}


# ---------------------------------------------------------------------------
# Core handlers — V7.0 flow with HTML widgets
# ---------------------------------------------------------------------------


async def _handle_dashboard(asset: Asset, profile: UserProfile):
    """V7.0 core flow: Show auto-widget dashboard for a token.

    Select Token → Auto-Widgets → (optionally) Setup Card → Confirm → Execute
    """
    async with cl.Step(name="Dashboard", type="tool") as step:
        step.output = f"Loading dashboard for {asset.symbol}..."
        dashboard = await mcp.get_auto_widgets(asset.symbol)

    # Render each widget as HTML via CustomElement
    if "QUICK_STATS" in dashboard:
        await _send_widget(render_quick_stats_html(dashboard["QUICK_STATS"]), "QUICK_STATS", asset.symbol)

    if "FLOW_PRESSURE" in dashboard:
        await _send_widget(render_flow_pressure_html(dashboard["FLOW_PRESSURE"]), "FLOW_PRESSURE", asset.symbol)

    if "MARKET_MOOD" in dashboard:
        await _send_widget(render_market_mood_html(dashboard["MARKET_MOOD"]), "MARKET_MOOD", asset.symbol)

    if "LEVELS" in dashboard:
        await _send_widget(render_levels_html(dashboard["LEVELS"]), "LEVELS", asset.symbol)

    if "INDICATORS" in dashboard:
        await _send_widget(render_indicators_html(dashboard["INDICATORS"]), "INDICATORS", asset.symbol)

    if "WHALE_ACTIVITY" in dashboard:
        await _send_widget(render_whale_tracker_html(dashboard["WHALE_ACTIVITY"]), "WHALE_TRACKER", asset.symbol)

    # Offer to generate setup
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


async def _handle_analyze(asset: Asset, profile: UserProfile):
    """Pull one-shot context snapshot and display as widget."""
    async with cl.Step(name="Context Snapshot", type="tool") as step:
        step.output = f"Pulling unified snapshot for {asset.symbol}..."
        snapshot = await build_snapshot(
            asset=asset.symbol,
            user_id=profile.user_id,
            timeframes=profile.analysis_config.default_timeframes,
        )
        cl.user_session.set("last_snapshot", snapshot)
        _save_coin_context()

    widget = render_snapshot(snapshot)
    await cl.Message(content=widget).send()


async def _handle_trade_plan(asset: Asset, profile: UserProfile):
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
            _save_coin_context()

    trade_agent: BaseAgent = cl.user_session.get("trade_agent")

    async with cl.Step(name=trade_agent.persona_name, type="llm") as step:
        step.output = f"{trade_agent.persona_name} analyzing snapshot..."
        plan = await trade_agent.generate_plan(snapshot, profile)

    cl.user_session.set("pending_plan", plan)
    _save_coin_context()

    # Step 1: Show Setup Card (HTML)
    setup_html = render_setup_card_html(plan, profile)
    await _send_widget(setup_html, "SETUP", asset.symbol)

    # Step 2: Show Confirm Dialog (HTML)
    mock = MockScenarios(asset=asset.symbol)
    confirm_data = mock.confirm_data(plan)
    confirm_html = render_confirm_html(confirm_data)
    await _send_widget(confirm_html, "CONFIRM", asset.symbol)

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


async def _handle_status():
    """Show status of all active positions for this asset."""
    positions: dict = cl.user_session.get("positions", {})

    if not positions:
        await cl.Message(content="No active positions for this asset.").send()
        return

    for pos_id, position in positions.items():
        html = render_position_status_html(position)
        await _send_widget(html, "POSITION_STATUS", position.asset)


async def _handle_global_feed():
    """Show the global feed with live events, setups, and alerts."""
    async with cl.Step(name="Global Feed", type="tool") as step:
        step.output = "Loading global feed..."
        feed_items = await mcp.get_global_feed()

    for item in feed_items:
        card = item["content"]

        if item["type"] == "ONCHAIN_EVENT":
            html = render_onchain_event_html(card)
            await _send_widget(html, "ONCHAIN_EVENT")
        elif item["type"] == "NEWS":
            html = render_news_html(card)
            await _send_widget(html, "NEWS")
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


async def _handle_model_info():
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


async def _handle_natural_language(text: str, asset: Asset, profile: UserProfile):
    """Handle free-form messages by interpreting intent."""

    analyze_keywords = {
        "what", "how", "look", "check", "show", "tell", "market", "price",
    }
    plan_keywords = {
        "buy", "sell", "long", "short", "entry", "trade", "open", "setup",
    }
    manage_keywords = {"stop", "close", "exit", "move", "take profit", "tp", "sl"}

    words = set(text.split())

    if words & plan_keywords:
        if await _check_credits(profile, "trade_plan"):
            profile = credit_manager.spend(profile, "trade_plan")
            _update_profile(profile)
            await _handle_trade_plan(asset, profile)
    elif words & manage_keywords:
        await _handle_status()
    elif words & analyze_keywords:
        if await _check_credits(profile, "analyze"):
            profile = credit_manager.spend(profile, "analyze")
            _update_profile(profile)
            await _handle_analyze(asset, profile)
    else:
        credits_status = credit_manager.render_credits_status(profile)
        await cl.Message(
            content=(
                f"I can help you with **{asset.symbol}**. Try:\n\n"
                "- **\"dashboard\"** — auto-widget overview (free)\n"
                "- **\"market mood\"** — sentiment analysis (1 cr)\n"
                "- **\"show whales\"** — whale tracker (2 cr)\n"
                "- **\"today's alpha\"** — trade setups (2 cr)\n"
                "- **\"analyze\"** — full context snapshot (5 cr)\n"
                "- **\"plan\"** — generate a trade plan (5 cr)\n"
                "- **\"is $TOKEN safe?\"** — on-chain deep dive (3 cr)\n"
                "- **\"ideas\"** — AI trade ideas (1 cr)\n"
                "- **\"compare\"** — ETH vs SOL comparison (2 cr)\n"
                "- **\"orders\"** — active orders status (free)\n"
                "- **\"risk\"** — risk warnings (free)\n"
                "- **\"audit\"** — decision trace (free)\n"
                "- **\"feed\"** — global events feed (free)\n"
                "- **\"status\"** — position status (free)\n"
                "- **\"model\"** — LLM provider info (free)\n"
                "- **\"reset profile\"** — re-run onboarding (free)\n\n"
                f"*{credits_status}*"
            ),
        ).send()


# ---------------------------------------------------------------------------
# Credit check helper
# ---------------------------------------------------------------------------


async def _check_credits(profile: UserProfile, task_type: str) -> bool:
    """Check if user can afford a task, show prompt if not."""
    if not credit_manager.can_afford(profile, task_type):
        await cl.Message(
            content=credit_manager.render_exhausted_prompt(profile)
        ).send()
        return False
    return True


# ---------------------------------------------------------------------------
# Action callbacks — Confirm -> Execute -> Receipt
# ---------------------------------------------------------------------------


@cl.action_callback("confirm_execute")
async def on_confirm_execute(action: cl.Action):
    """V7.0: Confirm → Execute → Trade Receipt → Position Management."""
    profile: UserProfile = cl.user_session.get("profile")

    if credit_manager.requires_deposit(profile, "confirm_execute"):
        await cl.Message(content=credit_manager.render_deposit_prompt()).send()
        return

    plan = cl.user_session.get("pending_plan")
    if not plan or plan.plan_id != action.payload.get("value", ""):
        await cl.Message(content="Plan not found or expired.").send()
        return

    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")

    async with cl.Step(name="Execution", type="tool") as step:
        step.output = "Sending orders to financial layer..."
        position = await financial_layer.execute_plan(plan)

    positions: dict = cl.user_session.get("positions", {})
    positions[position.position_id] = position
    cl.user_session.set("positions", positions)
    cl.user_session.set("pending_plan", None)
    _save_coin_context()

    # Step 1: Trade Receipt (HTML)
    mock = MockScenarios(asset=plan.asset)
    receipt = mock.trade_receipt(plan)
    receipt.position_id = position.position_id
    receipt_html = render_trade_receipt_html(receipt)
    await _send_widget(receipt_html, "TRADE_RECEIPT", plan.asset)

    # Step 2: Position Status (HTML)
    pos_html = render_position_status_html(position)
    await _send_widget(pos_html, "POSITION_STATUS", plan.asset)

    # Step 3: Position management actions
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

    await cl.Message(
        content="**Position is live.** Use the buttons below to manage it.",
        actions=actions,
    ).send()


@cl.action_callback("show_trace")
async def on_show_trace(action: cl.Action):
    """Show decision trace for a plan."""
    asset: Asset = cl.user_session.get("asset")
    plan = cl.user_session.get("pending_plan")

    mock = MockScenarios(asset=asset.symbol)
    trace = mock.decision_trace(plan)
    html = render_decision_trace_html(trace)
    await _send_widget(html, "DECISION_TRACE", asset.symbol)


@cl.action_callback("show_risk_warning")
async def on_show_risk_warning(action: cl.Action):
    """Show risk warning for a position."""
    asset: Asset = cl.user_session.get("asset")
    mock = MockScenarios(asset=asset.symbol)
    warning = mock.risk_warning()
    warning.position_id = action.payload.get("value", "")
    html = render_risk_warning_html(warning)
    await _send_widget(html, "RISK_WARNING", asset.symbol)


@cl.action_callback("cancel_plan")
async def on_cancel_plan(action: cl.Action):
    cl.user_session.set("pending_plan", None)
    _save_coin_context()
    await cl.Message(content="Trade plan cancelled.").send()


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
    if not await _check_credits(profile, "trade_plan"):
        return
    profile = credit_manager.spend(profile, "trade_plan")
    _update_profile(profile)
    await _handle_trade_plan(asset, profile)


@cl.action_callback("apply_setup")
async def on_apply_setup(action: cl.Action):
    """Apply a setup from the global feed to generate a trade plan."""
    profile: UserProfile = cl.user_session.get("profile")
    asset_symbol = action.payload.get("value", "")
    asset = KNOWN_ASSETS.get(asset_symbol)
    if asset and profile:
        await _handle_trade_plan(asset, profile)


# ---------------------------------------------------------------------------
# Position management action callbacks
# ---------------------------------------------------------------------------


@cl.action_callback("check_position")
async def on_check_position(action: cl.Action):
    action_value = action.payload.get("value", "")
    positions: dict = cl.user_session.get("positions", {})
    position = positions.get(action_value)
    if not position:
        await cl.Message(content="Position not found.").send()
        return

    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")

    snapshot = await build_snapshot(
        asset=asset.symbol,
        user_id=profile.user_id,
        timeframes=profile.analysis_config.default_timeframes,
    )

    position_agent: PositionAgent = cl.user_session.get("position_agent")
    position = position_agent.evaluate(position, snapshot, profile)
    positions[action_value] = position
    _save_coin_context()

    html = render_position_status_html(position)
    await _send_widget(html, "POSITION_STATUS", asset.symbol)


@cl.action_callback("move_stop_be")
async def on_move_stop_breakeven(action: cl.Action):
    action_value = action.payload.get("value", "")
    positions: dict = cl.user_session.get("positions", {})
    position = positions.get(action_value)
    if not position:
        await cl.Message(content="Position not found.").send()
        return

    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    async with cl.Step(name="Modify Stop", type="tool") as step:
        step.output = (
            f"Moving stop to breakeven (${position.entry_avg:,.2f})..."
        )
        result = await financial_layer.modify_stop(
            action_value, position.entry_avg
        )

    await cl.Message(
        content=(
            f"Stop-loss moved to breakeven: **${position.entry_avg:,.2f}**\n"
            f"Status: {result.get('status', 'unknown')}"
        )
    ).send()


@cl.action_callback("partial_close")
async def on_partial_close(action: cl.Action):
    action_value = action.payload.get("value", "")
    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    async with cl.Step(name="Partial Close", type="tool") as step:
        step.output = "Closing 50% of position..."
        result = await financial_layer.partial_close(action_value, 50.0)

    await cl.Message(
        content=(
            f"Partial close executed: **50%** of position\n"
            f"Status: {result.get('status', 'unknown')}"
        )
    ).send()


@cl.action_callback("cancel_position")
async def on_cancel_position(action: cl.Action):
    action_value = action.payload.get("value", "")
    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    async with cl.Step(name="Cancel Orders", type="tool") as step:
        step.output = "Cancelling all orders..."
        result = await financial_layer.cancel_orders(action_value)

    positions: dict = cl.user_session.get("positions", {})
    if action_value in positions:
        del positions[action_value]
        cl.user_session.set("positions", positions)
    _save_coin_context()

    await cl.Message(
        content=f"All orders cancelled.\nStatus: {result.get('status', 'unknown')}"
    ).send()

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
from mcp.orchestrator import MCPOrchestrator
from models.asset import Asset
from models.user_profile import UserProfile
from onboarding.flow import run_onboarding
from templates.registry import TemplateRegistry
from widgets.onboarding_widget import render_onboarding_summary
from widgets.trade_plan_widget import render_trade_plan
from widgets.setup_widget import render_setup_card
from widgets.position_widget import render_position_status
from widgets.snapshot_widget import render_snapshot
from widgets.quick_stats_widget import render_quick_stats
from widgets.flow_pressure_widget import render_flow_pressure
from widgets.levels_widget import render_levels
from widgets.indicators_widget import render_indicators
from widgets.market_mood_widget import render_market_mood
from widgets.whale_tracker_widget import render_whale_tracker
from widgets.token_onchain_widget import render_token_onchain
from widgets.narrative_pulse_widget import render_narrative_pulse
from widgets.portfolio_analysis_widget import render_portfolio_analysis
from widgets.btc_analysis_widget import render_btc_analysis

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
# Chat start — onboarding + welcome state
# ---------------------------------------------------------------------------


@cl.on_chat_start
async def on_chat_start():
    """Initialize chat session."""

    # Determine active asset from chat profile
    chat_profile = cl.user_session.get("chat_profile")
    asset_symbol = chat_profile if chat_profile in KNOWN_ASSETS else "ETH"
    asset = KNOWN_ASSETS[asset_symbol]

    cl.user_session.set("asset", asset)
    cl.user_session.set("positions", {})
    cl.user_session.set("chat_mode", "welcome")  # welcome / global / conversation

    # Initialize services
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    cl.user_session.set("position_agent", PositionAgent())
    cl.user_session.set(
        "financial_layer",
        FinancialLayer(
            base_url=os.environ.get("FINANCIAL_LAYER_URL", ""),
            api_key=os.environ.get("FINANCIAL_LAYER_API_KEY", ""),
        ),
    )
    cl.user_session.set("api_key", api_key)

    # Check if user has been onboarded
    profile = cl.user_session.get("profile")

    if not profile:
        profile = await run_onboarding()
        cl.user_session.set("profile", profile)

    # Create persona-based agent from profile
    agent = create_agent(profile, api_key=api_key)
    cl.user_session.set("trade_agent", agent)

    # Show welcome state with quick actions
    await _show_welcome(asset, profile)


async def _show_welcome(asset: Asset, profile: UserProfile):
    """Show the welcome chat panel state with quick action cards."""

    credits_status = credit_manager.render_credits_status(profile)
    agent: BaseAgent = cl.user_session.get("trade_agent")
    persona = agent.persona_name if agent else "Agent"

    await cl.Message(
        content=(
            f"## {asset.name} ({asset.pair})\n\n"
            f"Agent: **{persona}** ({agent.horizon if agent else ''})\n"
            f"Credits: {credits_status}\n\n"
            "**Quick Actions:**"
        ),
        actions=[
            cl.Action(name="show_dashboard", label="Dashboard", value=asset.symbol,
                      description="Auto-widget dashboard for this token"),
            cl.Action(name="quick_action", label="Market Mood (1cr)", value="sentiment",
                      description="Current market sentiment"),
            cl.Action(name="quick_action", label="Whale Moves (2cr)", value="whale_tracker",
                      description="Whale activity and flows"),
            cl.Action(name="quick_action", label="Trade Setup (2cr)", value="daily_alpha",
                      description="AI-generated trade setups"),
            cl.Action(name="quick_action", label="Full Analysis (5cr)", value="btc_analysis",
                      description="Comprehensive analysis report"),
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

    template = template_registry.get(action.value)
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
    # --- V7.0 Dashboard ---
    if text_lower in ("dashboard", "dash", "widgets", "overview"):
        await _handle_dashboard(asset, profile)
        return

    if text_lower in ("analyze", "analysis", "snapshot", "context"):
        if not await _check_credits(profile, "analyze"):
            return
        profile = credit_manager.spend(profile, "analyze")
        cl.user_session.set("profile", profile)
        await _handle_analyze(asset, profile)
        return

    if text_lower in ("plan", "trade", "trade plan", "setup"):
        if not await _check_credits(profile, "trade_plan"):
            return
        profile = credit_manager.spend(profile, "trade_plan")
        cl.user_session.set("profile", profile)
        await _handle_trade_plan(asset, profile)
        return

    if text_lower in ("status", "position", "positions"):
        await _handle_status()
        return

    if text_lower in ("settings", "profile", "config"):
        summary = render_onboarding_summary(profile)
        await cl.Message(content=summary).send()
        return

    if text_lower in ("feed", "global", "global feed"):
        await _handle_global_feed()
        return

    if text_lower in ("credits", "balance"):
        status = credit_manager.render_credits_status(profile)
        await cl.Message(content=f"**Credits:** {status}").send()
        return

    # --- Template matching ---
    template, params = template_registry.match(text_lower)
    if template:
        # Extract token from params or use current asset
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

    # Check deposit requirement
    if template.requires_deposit and credit_manager.requires_deposit(profile, template.credit_cost):
        await cl.Message(content=credit_manager.render_deposit_prompt()).send()
        return

    # Check credits
    if not await _check_credits(profile, template.credit_cost):
        return

    # Spend credits
    profile = credit_manager.spend(profile, template.credit_cost)
    cl.user_session.set("profile", profile)

    # Route to handler
    handler = _TEMPLATE_HANDLERS.get(template.name)
    if handler:
        await handler(asset, profile, params)
    else:
        await cl.Message(content=f"Template `{template.name}` is not yet implemented.").send()

    # Show credits remaining
    credits_left = credit_manager.render_credits_status(profile)
    await cl.Message(content=f"*{credits_left}*").send()

    # Activation prompts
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
# Template handlers
# ---------------------------------------------------------------------------


async def _handle_sentiment(asset: Asset, profile: UserProfile, params: dict):
    """Template: sentiment / market mood."""
    token = params.get("token", asset.symbol).upper()

    async with cl.Step(name="Market Mood", type="tool") as step:
        step.output = f"Fetching sentiment for {token}..."
        card = await mcp.get_market_mood(token)

    widget = render_market_mood(card)
    await cl.Message(content=widget).send()


async def _handle_whale_tracker(asset: Asset, profile: UserProfile, params: dict):
    """Template: whale tracker."""
    async with cl.Step(name="Whale Tracker", type="tool") as step:
        step.output = f"Tracking whales for {asset.symbol}..."
        card = await mcp.get_whale_tracker(asset.symbol)

    widget = render_whale_tracker(card)
    await cl.Message(content=widget).send()


async def _handle_token_safety(asset: Asset, profile: UserProfile, params: dict):
    """Template: is $TOKEN safe?"""
    token = params.get("token", asset.symbol).upper()

    async with cl.Step(name="Token Onchain", type="tool") as step:
        step.output = f"Running on-chain analysis for {token}..."
        card = await mcp.get_token_onchain(token)

    widget = render_token_onchain(card)
    await cl.Message(content=widget).send()

    # If score > 70, suggest setup
    if card.safety_score >= 70:
        await cl.Message(
            content=f"Safety score: **{card.safety_score}/100** — looks reasonable. "
            f"Want a trade setup for {token}?",
            actions=[
                cl.Action(name="quick_action", label="Generate Setup", value="daily_alpha"),
            ],
        ).send()
    elif card.safety_score < 50:
        await cl.Message(
            content=f"Safety score: **{card.safety_score}/100** — proceed with caution. "
            "Multiple risk flags detected."
        ).send()


async def _handle_daily_alpha(asset: Asset, profile: UserProfile, params: dict):
    """Template: today's alpha / daily brief."""

    # Market mood
    async with cl.Step(name="Market Mood", type="tool") as step:
        step.output = "Fetching market mood..."
        mood_card = await mcp.get_market_mood(asset.symbol)
    await cl.Message(content=render_market_mood(mood_card)).send()

    # Generate trade plan as the setup
    await _handle_trade_plan(asset, profile)


async def _handle_narrative(asset: Asset, profile: UserProfile, params: dict):
    """Template: narrative pulse."""
    async with cl.Step(name="Narrative Pulse", type="tool") as step:
        step.output = "Scanning narratives..."
        card = await mcp.get_narrative_pulse()

    widget = render_narrative_pulse(card)
    await cl.Message(content=widget).send()


async def _handle_portfolio_analysis(asset: Asset, profile: UserProfile, params: dict):
    """Template: analyze my portfolio."""
    async with cl.Step(name="Portfolio Analysis", type="tool") as step:
        step.output = "Analyzing portfolio..."
        card = await mcp.get_portfolio_analysis(profile.user_id)

    widget = render_portfolio_analysis(card)
    await cl.Message(content=widget).send()

    # Offer rebalance
    if card.rebalance_suggestions:
        await cl.Message(
            content="Want to execute the suggested rebalance?",
            actions=[
                cl.Action(name="quick_action", label="Execute Rebalance", value="rebalance"),
                cl.Action(name="dismiss", label="Not now", value="dismiss"),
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

    widget = render_btc_analysis(card)
    await cl.Message(content=widget).send()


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
}


# ---------------------------------------------------------------------------
# Core handlers (existing)
# ---------------------------------------------------------------------------


async def _handle_dashboard(asset: Asset, profile: UserProfile):
    """V7.0 core flow: Show auto-widget dashboard for a token.

    Select Token → Auto-Widgets → (optionally) Setup Card → Confirm → Execute
    """
    async with cl.Step(name="Dashboard", type="tool") as step:
        step.output = f"Loading dashboard for {asset.symbol}..."
        dashboard = await mcp.get_auto_widgets(asset.symbol)

    # Render each widget card
    if "QUICK_STATS" in dashboard:
        await cl.Message(content=render_quick_stats(dashboard["QUICK_STATS"])).send()

    if "FLOW_PRESSURE" in dashboard:
        await cl.Message(content=render_flow_pressure(dashboard["FLOW_PRESSURE"])).send()

    if "MARKET_MOOD" in dashboard:
        await cl.Message(content=render_market_mood(dashboard["MARKET_MOOD"])).send()

    if "LEVELS" in dashboard:
        await cl.Message(content=render_levels(dashboard["LEVELS"])).send()

    if "INDICATORS" in dashboard:
        await cl.Message(content=render_indicators(dashboard["INDICATORS"])).send()

    if "WHALE_ACTIVITY" in dashboard:
        await cl.Message(content=render_whale_tracker(dashboard["WHALE_ACTIVITY"])).send()

    # Offer to generate setup
    agent: BaseAgent = cl.user_session.get("trade_agent")
    persona = agent.persona_name if agent else "Agent"
    await cl.Message(
        content=f"Dashboard loaded. **{persona}** is ready to generate a setup.",
        actions=[
            cl.Action(name="generate_setup", label="Generate Setup (5cr)", value=asset.symbol,
                      description="Generate a trade setup based on dashboard data"),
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

    widget = render_snapshot(snapshot)
    await cl.Message(content=widget).send()


async def _handle_trade_plan(asset: Asset, profile: UserProfile):
    """Generate and display a trade plan using persona-based agent."""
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

    trade_agent: BaseAgent = cl.user_session.get("trade_agent")

    async with cl.Step(name=trade_agent.persona_name, type="llm") as step:
        step.output = f"{trade_agent.persona_name} analyzing snapshot..."
        plan = await trade_agent.generate_plan(snapshot, profile)

    cl.user_session.set("pending_plan", plan)

    # Use V7.0 setup card (enhanced trade plan widget)
    setup_widget = render_setup_card(plan, profile)
    await cl.Message(content=setup_widget).send()

    # Confirm -> Execute
    actions = [
        cl.Action(
            name="confirm_execute", label="Confirm & Execute", value=plan.plan_id,
            description="Send this plan to the financial layer for execution",
        ),
        cl.Action(
            name="cancel_plan", label="Cancel", value=plan.plan_id,
            description="Discard this plan",
        ),
    ]

    await cl.Message(
        content="**Ready for execution.** Confirm to send orders to the financial layer.",
        actions=actions,
    ).send()


async def _handle_status():
    """Show status of all active positions for this asset."""
    positions: dict = cl.user_session.get("positions", {})

    if not positions:
        await cl.Message(content="No active positions for this asset.").send()
        return

    for pos_id, position in positions.items():
        widget = render_position_status(position)
        await cl.Message(content=widget).send()


async def _handle_global_feed():
    """Show the global feed with live events, setups, and alerts."""
    async with cl.Step(name="Global Feed", type="tool") as step:
        step.output = "Loading global feed..."
        feed_items = await mcp.get_global_feed()

    for item in feed_items:
        card = item["content"]
        age = item["age"]

        if item["type"] == "ONCHAIN_EVENT":
            await cl.Message(
                content=(
                    f"**ONCHAIN EVENT** — {age}\n\n"
                    f"{card.description}\n"
                    f"*{card.context}*"
                ),
            ).send()
        elif item["type"] == "NEWS":
            assets_str = ", ".join(card.assets)
            await cl.Message(
                content=(
                    f"**NEWS** — {age}\n\n"
                    f"{card.headline}\n"
                    f"Impact: {card.impact.title()} | Assets: {assets_str}"
                ),
            ).send()
        elif item["type"] == "SETUP":
            await cl.Message(
                content=(
                    f"**SETUP** — {card.asset} {card.side} — {age}\n\n"
                    f"\"{card.thesis_short}\"\n"
                    f"Entry: ${card.entry_price:,.0f} | SL: {card.sl_pct}%\n"
                    f"Conf: {card.confidence}"
                ),
                actions=[
                    cl.Action(
                        name="apply_setup", label="Apply Order", value=card.asset,
                        description="Apply this setup to the order panel",
                    ),
                ],
            ).send()


async def _handle_natural_language(text: str, asset: Asset, profile: UserProfile):
    """Handle free-form messages by interpreting intent."""

    analyze_keywords = {"what", "how", "look", "check", "show", "tell", "market", "price"}
    plan_keywords = {"buy", "sell", "long", "short", "entry", "trade", "open", "setup"}
    manage_keywords = {"stop", "close", "exit", "move", "take profit", "tp", "sl"}

    words = set(text.split())

    if words & plan_keywords:
        if await _check_credits(profile, "trade_plan"):
            profile = credit_manager.spend(profile, "trade_plan")
            cl.user_session.set("profile", profile)
            await _handle_trade_plan(asset, profile)
    elif words & manage_keywords:
        await _handle_status()
    elif words & analyze_keywords:
        if await _check_credits(profile, "analyze"):
            profile = credit_manager.spend(profile, "analyze")
            cl.user_session.set("profile", profile)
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
                "- **\"feed\"** — global events feed (free)\n"
                "- **\"status\"** — position status (free)\n\n"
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
# Action callbacks — Confirm -> Execute
# ---------------------------------------------------------------------------


@cl.action_callback("confirm_execute")
async def on_confirm_execute(action: cl.Action):
    """One-step confirm -> execute."""
    profile: UserProfile = cl.user_session.get("profile")

    # Check deposit
    if credit_manager.requires_deposit(profile, "confirm_execute"):
        await cl.Message(content=credit_manager.render_deposit_prompt()).send()
        return

    plan = cl.user_session.get("pending_plan")
    if not plan or plan.plan_id != action.value:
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

    widget = render_position_status(position)
    await cl.Message(content=widget).send()

    actions = [
        cl.Action(name="check_position", label="Refresh Status", value=position.position_id),
        cl.Action(name="move_stop_be", label="Stop -> Breakeven", value=position.position_id),
        cl.Action(name="partial_close", label="Close 50%", value=position.position_id),
        cl.Action(name="cancel_position", label="Cancel All", value=position.position_id),
    ]

    await cl.Message(
        content="**Position is live.** Use the buttons below to manage it.",
        actions=actions,
    ).send()


@cl.action_callback("cancel_plan")
async def on_cancel_plan(action: cl.Action):
    cl.user_session.set("pending_plan", None)
    await cl.Message(content="Trade plan cancelled.").send()


@cl.action_callback("dismiss")
async def on_dismiss(action: cl.Action):
    pass  # Dismiss the prompt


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
    cl.user_session.set("profile", profile)
    await _handle_trade_plan(asset, profile)


@cl.action_callback("apply_setup")
async def on_apply_setup(action: cl.Action):
    """Apply a setup from the global feed to generate a trade plan."""
    profile: UserProfile = cl.user_session.get("profile")
    asset_symbol = action.value
    asset = KNOWN_ASSETS.get(asset_symbol)
    if asset and profile:
        await _handle_trade_plan(asset, profile)


# ---------------------------------------------------------------------------
# Position management action callbacks
# ---------------------------------------------------------------------------


@cl.action_callback("check_position")
async def on_check_position(action: cl.Action):
    positions: dict = cl.user_session.get("positions", {})
    position = positions.get(action.value)
    if not position:
        await cl.Message(content="Position not found.").send()
        return

    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")

    snapshot = await build_snapshot(
        asset=asset.symbol, user_id=profile.user_id,
        timeframes=profile.analysis_config.default_timeframes,
    )

    position_agent: PositionAgent = cl.user_session.get("position_agent")
    position = position_agent.evaluate(position, snapshot, profile)
    positions[action.value] = position

    widget = render_position_status(position)
    await cl.Message(content=widget).send()


@cl.action_callback("move_stop_be")
async def on_move_stop_breakeven(action: cl.Action):
    positions: dict = cl.user_session.get("positions", {})
    position = positions.get(action.value)
    if not position:
        await cl.Message(content="Position not found.").send()
        return

    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    async with cl.Step(name="Modify Stop", type="tool") as step:
        step.output = f"Moving stop to breakeven (${position.entry_avg:,.2f})..."
        result = await financial_layer.modify_stop(action.value, position.entry_avg)

    await cl.Message(
        content=f"Stop-loss moved to breakeven: **${position.entry_avg:,.2f}**\n"
        f"Status: {result.get('status', 'unknown')}"
    ).send()


@cl.action_callback("partial_close")
async def on_partial_close(action: cl.Action):
    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    async with cl.Step(name="Partial Close", type="tool") as step:
        step.output = "Closing 50% of position..."
        result = await financial_layer.partial_close(action.value, 50.0)

    await cl.Message(
        content=f"Partial close executed: **50%** of position\n"
        f"Status: {result.get('status', 'unknown')}"
    ).send()


@cl.action_callback("cancel_position")
async def on_cancel_position(action: cl.Action):
    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    async with cl.Step(name="Cancel Orders", type="tool") as step:
        step.output = "Cancelling all orders..."
        result = await financial_layer.cancel_orders(action.value)

    positions: dict = cl.user_session.get("positions", {})
    if action.value in positions:
        del positions[action.value]
        cl.user_session.set("positions", positions)

    await cl.Message(
        content=f"All orders cancelled.\nStatus: {result.get('status', 'unknown')}"
    ).send()

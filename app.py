"""RateXAI Trading Chat — Main Chainlit Application.

Chat = control plane for analytics, decisions, and actions.
Each asset gets its own chat session (tab). The agent works from
context snapshots, not user text. All outputs are widget-based.

Flow:
  1. Onboarding → auto-config
  2. Asset discovery → open asset tab
  3. One-shot snapshot → context pull
  4. Trade plan → widget preset
  5. Confirm → execute (one step)
  6. Position management → risk-first monitoring
"""

from __future__ import annotations

import os
import uuid

import chainlit as cl

from agents.trade_plan_agent import TradePlanAgent
from agents.position_agent import PositionAgent
from context.snapshot import build_snapshot
from execution.financial_layer import FinancialLayer
from models.asset import Asset
from models.user_profile import UserProfile
from onboarding.flow import run_onboarding
from widgets.onboarding_widget import render_onboarding_summary
from widgets.trade_plan_widget import render_trade_plan
from widgets.position_widget import render_position_status
from widgets.snapshot_widget import render_snapshot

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

# ---------------------------------------------------------------------------
# Chat profiles — one per asset (tabs)
# ---------------------------------------------------------------------------


@cl.set_chat_profiles
async def chat_profiles():
    """Define per-asset chat profiles (tabs).

    Each asset is a separate chat thread with its own context.
    """
    return [
        cl.ChatProfile(
            name=asset.symbol,
            markdown_description=f"{asset.name} ({asset.pair})",
        )
        for asset in KNOWN_ASSETS.values()
    ]


# ---------------------------------------------------------------------------
# Chat start — onboarding + asset context
# ---------------------------------------------------------------------------


@cl.on_chat_start
async def on_chat_start():
    """Initialize chat session.

    First session: run onboarding.
    Subsequent sessions: load profile and show asset context.
    """
    # Determine active asset from chat profile
    chat_profile = cl.user_session.get("chat_profile")
    asset_symbol = chat_profile if chat_profile in KNOWN_ASSETS else "ETH"
    asset = KNOWN_ASSETS[asset_symbol]

    cl.user_session.set("asset", asset)
    cl.user_session.set("positions", {})

    # Initialize agents
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    cl.user_session.set("trade_agent", TradePlanAgent(api_key=api_key))
    cl.user_session.set("position_agent", PositionAgent())
    cl.user_session.set(
        "financial_layer",
        FinancialLayer(
            base_url=os.environ.get("FINANCIAL_LAYER_URL", ""),
            api_key=os.environ.get("FINANCIAL_LAYER_API_KEY", ""),
        ),
    )

    # Check if user has been onboarded
    profile = cl.user_session.get("profile")

    if not profile:
        # Run smart onboarding
        profile = await run_onboarding()
        cl.user_session.set("profile", profile)

    # Show asset context
    await cl.Message(
        content=f"## {asset.name} ({asset.pair})\n\n"
        f"Chat is active for **{asset.symbol}**. "
        "Ask me to analyze, build a trade plan, or manage positions.\n\n"
        "**Commands:**\n"
        "- `analyze` — pull context snapshot and show analysis\n"
        "- `plan` — generate a trade plan\n"
        "- `status` — show position status\n"
        "- `settings` — view/edit your profile"
    ).send()


# ---------------------------------------------------------------------------
# Message handler — main chat loop
# ---------------------------------------------------------------------------


@cl.on_message
async def on_message(message: cl.Message):
    """Handle user messages.

    Routes commands to the appropriate agent flow.
    Natural language is interpreted for intent.
    """
    text = message.content.strip().lower()
    profile: UserProfile | None = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")

    if not profile:
        await cl.Message(content="Please complete onboarding first.").send()
        return

    # --- Command routing ---
    if text in ("analyze", "analysis", "snapshot", "context"):
        await _handle_analyze(asset, profile)

    elif text in ("plan", "trade", "trade plan", "setup"):
        await _handle_trade_plan(asset, profile)

    elif text in ("status", "position", "positions"):
        await _handle_status()

    elif text in ("settings", "profile", "config"):
        summary = render_onboarding_summary(profile)
        await cl.Message(content=summary).send()

    else:
        # Natural language fallback — try to interpret intent
        await _handle_natural_language(text, asset, profile)


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------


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
    """Generate and display a trade plan."""

    # First ensure we have a snapshot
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

    # Generate plan
    trade_agent: TradePlanAgent = cl.user_session.get("trade_agent")

    async with cl.Step(name="Trade Plan Agent", type="llm") as step:
        step.output = "Analyzing snapshot and generating trade plan..."
        plan = await trade_agent.generate_plan(snapshot, profile)

    cl.user_session.set("pending_plan", plan)

    # Display plan widget
    plan_widget = render_trade_plan(plan)
    await cl.Message(content=plan_widget).send()

    # Confirm → Execute button
    actions = [
        cl.Action(
            name="confirm_execute",
            label="Confirm & Execute",
            value=plan.plan_id,
            description="Send this plan to the financial layer for execution",
        ),
        cl.Action(
            name="cancel_plan",
            label="Cancel",
            value=plan.plan_id,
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


async def _handle_natural_language(text: str, asset: Asset, profile: UserProfile):
    """Handle free-form messages by interpreting intent."""

    # Simple keyword-based intent detection
    # In production: use Claude for intent classification
    analyze_keywords = {"what", "how", "look", "check", "show", "tell", "market", "price"}
    plan_keywords = {"buy", "sell", "long", "short", "entry", "trade", "open", "setup"}
    manage_keywords = {"stop", "close", "exit", "move", "take profit", "tp", "sl"}

    words = set(text.split())

    if words & plan_keywords:
        await _handle_trade_plan(asset, profile)
    elif words & manage_keywords:
        await _handle_status()
    elif words & analyze_keywords:
        await _handle_analyze(asset, profile)
    else:
        await cl.Message(
            content=f"I can help you with **{asset.symbol}**. Try:\n"
            "- `analyze` — market context snapshot\n"
            "- `plan` — generate a trade plan\n"
            "- `status` — position status\n"
            "- Or describe what you want in natural language."
        ).send()


# ---------------------------------------------------------------------------
# Action callbacks — Confirm → Execute
# ---------------------------------------------------------------------------


@cl.action_callback("confirm_execute")
async def on_confirm_execute(action: cl.Action):
    """One-step confirm → execute.

    Sends the pending trade plan to the financial layer.
    """
    plan = cl.user_session.get("pending_plan")
    if not plan or plan.plan_id != action.value:
        await cl.Message(content="Plan not found or expired.").send()
        return

    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")

    async with cl.Step(name="Execution", type="tool") as step:
        step.output = "Sending orders to financial layer..."
        position = await financial_layer.execute_plan(plan)

    # Store position
    positions: dict = cl.user_session.get("positions", {})
    positions[position.position_id] = position
    cl.user_session.set("positions", positions)
    cl.user_session.set("pending_plan", None)

    # Show position widget
    widget = render_position_status(position)
    await cl.Message(content=widget).send()

    # Position management actions
    actions = [
        cl.Action(
            name="check_position",
            label="Refresh Status",
            value=position.position_id,
            description="Get latest position state",
        ),
        cl.Action(
            name="move_stop_be",
            label="Stop → Breakeven",
            value=position.position_id,
            description="Move stop-loss to entry price",
        ),
        cl.Action(
            name="partial_close",
            label="Close 50%",
            value=position.position_id,
            description="Close 50% of the position",
        ),
        cl.Action(
            name="cancel_position",
            label="Cancel All",
            value=position.position_id,
            description="Cancel all orders and close position",
        ),
    ]

    await cl.Message(
        content="**Position is live.** Use the buttons below to manage it, "
        "or type `status` for updates.",
        actions=actions,
    ).send()


@cl.action_callback("cancel_plan")
async def on_cancel_plan(action: cl.Action):
    """Cancel a pending trade plan."""
    cl.user_session.set("pending_plan", None)
    await cl.Message(content="Trade plan cancelled.").send()


# ---------------------------------------------------------------------------
# Position management action callbacks
# ---------------------------------------------------------------------------


@cl.action_callback("check_position")
async def on_check_position(action: cl.Action):
    """Refresh and display position status with risk evaluation."""
    positions: dict = cl.user_session.get("positions", {})
    position = positions.get(action.value)

    if not position:
        await cl.Message(content="Position not found.").send()
        return

    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")

    # Get fresh snapshot
    snapshot = await build_snapshot(
        asset=asset.symbol,
        user_id=profile.user_id,
        timeframes=profile.analysis_config.default_timeframes,
    )

    # Run position agent evaluation
    position_agent: PositionAgent = cl.user_session.get("position_agent")
    position = position_agent.evaluate(position, snapshot, profile)
    positions[action.value] = position

    widget = render_position_status(position)
    await cl.Message(content=widget).send()


@cl.action_callback("move_stop_be")
async def on_move_stop_breakeven(action: cl.Action):
    """Move stop-loss to breakeven (entry price)."""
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
    """Close 50% of the position."""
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
    """Cancel all orders for a position."""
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

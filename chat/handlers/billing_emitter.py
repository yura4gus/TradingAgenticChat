"""Billing, credits, profile, asset, setup, and LLM state emission.

Extracted from ``state_emitters.py`` in Phase 2 architecture split.
Handles: send_credits_state, send_asset_state, send_setup_state,
send_profile_state, send_llm_state, check_credits.
"""

from __future__ import annotations

from typing import Any

from agents.base import BaseAgent
from chat.handlers.emitter_common import _buffer_state_event, logger
from chat.message_bus import bus
from credits.manager import TASK_COSTS
from models.asset import Asset
from models.user_profile import UserProfile
from runtime.session.bindings import typed_session as ts
from runtime.session.state import credit_manager, save_coin_context


async def send_credits_state(profile: UserProfile) -> None:
    """Emit credits state for static frontend counter."""
    active_asset = ts.asset
    resolved_symbol = active_asset.symbol if active_asset else ""
    limit = credit_manager.get_daily_limit(profile)
    command_costs = {
        "dashboard": 0,
        "market mood": int(TASK_COSTS.get("sentiment", TASK_COSTS["quick_qa"]).value),
        "feed": 0,
        "today's alpha": int(TASK_COSTS.get("daily_alpha", TASK_COSTS["SETUP"]).value),
        "ideas": int(TASK_COSTS.get("quick_qa", TASK_COSTS["MARKET_MOOD"]).value),
        "plan": int(TASK_COSTS["trade_plan"].value),
        "analyze": int(TASK_COSTS["analyze"].value),
        "orders": 0,
        "status": 0,
    }
    payload = {
        "event": "credits_state",
        "balance": profile.credits_balance,
        "dailyLimit": limit,
        "status": credit_manager.render_credits_status(profile),
        "tier": profile.subscription_tier.value,
        "commandCosts": command_costs,
    }
    _buffer_state_event(resolved_symbol, payload)
    await bus.send_state(payload)


async def send_asset_state(asset: Asset) -> None:
    """Emit active server-side asset context for frontend debug/status UI."""
    payload = {
        "event": "asset_state",
        "symbol": asset.symbol,
        "pair": asset.pair,
        "name": asset.name,
    }
    await bus.send_state(payload)


async def send_chat_state(asset: Asset) -> None:
    """Emit chat_state with chatId so frontend can update URL and isolate messages."""
    from runtime.session.state import get_coin_session

    cs = get_coin_session(asset.symbol)
    payload = {
        "event": "chat_state",
        "chatId": cs.chat_id,
        "assetSymbol": asset.symbol,
    }
    await bus.send_state(payload)


async def send_setup_state(asset_symbol: str = "") -> None:
    """Emit state for all known trade setups in current session."""
    setups = ts.trade_setups
    resolved_symbol = (asset_symbol or "").upper()
    if not resolved_symbol:
        active_asset = ts.asset
        resolved_symbol = active_asset.symbol if active_asset else ""
    compact: list[dict[str, Any]] = []
    for setup in setups.values():
        setup_asset = str(setup.get("asset", "")).upper()
        if resolved_symbol and setup_asset and setup_asset != resolved_symbol:
            continue
        plan_data = setup.get("planData") or {}
        entries = plan_data.get("entries") or []
        take_profits = plan_data.get("take_profits") or []
        first_entry = entries[0] if entries else {}
        first_tp = take_profits[0] if take_profits else {}
        compact.append(
            {
                "planId": setup.get("planId"),
                "asset": setup.get("asset"),
                "status": setup.get("status"),
                "side": setup.get("side"),
                "timeframe": setup.get("timeframe") or plan_data.get("timeframe"),
                "entry": setup.get("entry") or first_entry.get("price"),
                "target": setup.get("target") or first_tp.get("price"),
                "stop": setup.get("stop") or plan_data.get("stop_loss"),
                "riskPct": setup.get("riskPct") or plan_data.get("allocation_pct"),
                "expectedRr": setup.get("expectedRr") or plan_data.get("expected_rr"),
                "executionStatus": setup.get("executionStatus", "pending"),
                "confirmed": bool(setup.get("confirmed", False)),
                "executed": bool(setup.get("executed", False)),
                "positionId": setup.get("positionId"),
                "createdAt": setup.get("createdAt"),
                "updatedAt": setup.get("updatedAt"),
            }
        )
    payload = {
        "event": "setup_state",
        "assetSymbol": resolved_symbol,
        "setups": compact,
    }

    if resolved_symbol:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        cs.setup_state = payload
        try:
            await save_coin_context(resolved_symbol)
        except Exception:
            logger.debug("Failed to persist setup state for %s", resolved_symbol)

    await bus.send_state(payload)


async def send_profile_state(profile: UserProfile) -> None:
    """Emit compact user profile metadata for frontend settings menu."""
    payload = {
        "event": "profile_state",
        "style": profile.style.value,
        "riskProfile": profile.risk_profile.value,
        "goals": [g.value for g in profile.goals],
        "subscriptionTier": profile.subscription_tier.value,
    }
    await bus.send_state(payload)


async def send_llm_state() -> None:
    """Emit active LLM provider/model metadata for frontend settings panel."""
    agent: BaseAgent | None = ts.trade_agent
    provider = (getattr(agent, "provider_name", "") or "unknown").strip() or "unknown"
    model = (getattr(agent, "model_id", "") or "unknown").strip() or "unknown"
    payload = {
        "event": "llm_state",
        "provider": provider,
        "model": model,
        "available": ["Claude", "Qwen", "Demo"],
        "hint": "Set LLM_PROVIDER env var to switch (auto/claude/qwen/demo)",
    }
    await bus.send_state(payload)


async def check_credits(profile: UserProfile, task_type: str) -> bool:
    """Check if user can afford a task, show prompt if not."""
    if not credit_manager.can_afford(profile, task_type):
        await bus.send_message(credit_manager.render_exhausted_prompt(profile))
        return False
    return True

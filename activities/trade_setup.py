"""Trade setup storage activities."""

from __future__ import annotations

from datetime import datetime, timezone

from runtime.session.adapter import session
from runtime.session.state import save_coin_context


def build_setup_entry(plan) -> dict:
    """Build a trade setup dict from a TradePlan."""
    now_iso = datetime.now(timezone.utc).isoformat()
    first_entry = plan.entries[0].price if plan.entries else None
    first_tp = plan.take_profits[0].price if plan.take_profits else None
    return {
        "planId": plan.plan_id,
        "asset": plan.asset,
        "status": "draft",
        "side": plan.side,
        "timeframe": plan.timeframe,
        "entry": first_entry,
        "target": first_tp,
        "stop": plan.stop_loss,
        "riskPct": plan.allocation_pct,
        "expectedRr": plan.expected_rr,
        "executionStatus": "pending",
        "confirmed": False,
        "executed": False,
        "createdAt": now_iso,
        "updatedAt": now_iso,
        "planData": plan.model_dump(mode="json"),
        "_setup_version": 1,
    }


async def store_trade_setup(plan, asset_symbol: str) -> dict:
    """Store a trade setup in session and save context. Returns the setup entry."""
    entry = build_setup_entry(plan)
    setups: dict = session.get("trade_setups", {})
    setups[plan.plan_id] = entry
    session.set("trade_setups", setups)
    await save_coin_context(asset_symbol)
    return entry


def build_confirm_data(plan, profile):
    """Build ConfirmData from a trade plan and profile."""
    from widgets.html.confirm import ConfirmData

    avg_entry = plan.avg_entry_price()
    side = plan.side.value if hasattr(plan.side, "value") else plan.side
    return ConfirmData(
        asset=plan.asset,
        side=side,
        entry_price=round(avg_entry, 2),
        stop_loss=plan.stop_loss,
        take_profits=[{"price": tp.price, "label": tp.label} for tp in plan.take_profits],
        allocation_pct=plan.allocation_pct,
        allocation_usd=round(profile.credits_balance * plan.allocation_pct / 100, 2),
        risk_reward=plan.expected_rr,
        plan_id=plan.plan_id,
    )

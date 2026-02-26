from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class OrderSide(str, Enum):
    BUY = "buy"
    SELL = "sell"


class EntryOrder(BaseModel):
    price: float
    size_pct: float = Field(description="Size as % of total allocation")
    order_type: str = "limit"


class TakeProfitLevel(BaseModel):
    price: float
    close_pct: float = Field(description="% of position to close at this level")
    label: str = Field(description="TP1, TP2, TP3")


class TradePlan(BaseModel):
    """Structured trade plan — the key output widget."""

    plan_id: str
    asset: str
    side: OrderSide
    timeframe: str

    # Allocation
    allocation_pct: float = Field(description="Allocation as % of portfolio")
    allocation_risk_units: float = Field(description="Allocation in risk units")

    # Entry
    entries: list[EntryOrder] = Field(description="Entry orders (single or staged)")

    # Risk management
    stop_loss: float
    take_profits: list[TakeProfitLevel]
    expected_rr: float = Field(description="Expected risk/reward ratio")

    # Reasoning
    thesis: str = Field(description="Why this trade")
    invalidation: str = Field(description="What breaks the scenario")
    cancel_conditions: list[str] = Field(description="Auto-cancel conditions")

    # Snapshot reference
    snapshot_id: str = Field(description="ID of the context snapshot used")

    def avg_entry_price(self) -> float:
        total_weight = sum(e.size_pct for e in self.entries)
        if total_weight == 0:
            return 0.0
        return sum(e.price * e.size_pct for e in self.entries) / total_weight

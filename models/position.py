from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class ExecutionStatus(str, Enum):
    ACCEPTED = "accepted"
    PLACED = "placed"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    ERROR = "error"


class PositionStatus(str, Enum):
    PENDING = "pending"
    OPEN = "open"
    PARTIAL_EXIT = "partial_exit"
    CLOSED = "closed"
    STOPPED = "stopped"
    CANCELLED = "cancelled"


class OrderState(BaseModel):
    order_id: str
    order_type: str  # entry / stop / tp1 / tp2 / tp3
    price: float
    status: ExecutionStatus
    filled_qty: float = 0.0
    error_reason: str | None = None


class Position(BaseModel):
    """Live position state tracked by the chat."""

    position_id: str
    plan_id: str
    asset: str
    side: str
    status: PositionStatus = PositionStatus.PENDING

    entry_avg: float = 0.0
    current_price: float = 0.0
    size: float = 0.0
    unrealized_pnl: float = 0.0
    unrealized_pnl_pct: float = 0.0

    orders: list[OrderState] = Field(default_factory=list)

    risk_warnings: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)

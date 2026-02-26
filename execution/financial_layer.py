"""Financial layer interface.

Chat = control plane (analysis, plan, confirm, monitor).
Financial layer = execution + accounting (orders, balances, PnL).

This module defines the interface between the two layers.
In production: HTTP client calling the financial layer API.
"""

from __future__ import annotations

import uuid
from typing import Any

from models.position import ExecutionStatus, OrderState, Position, PositionStatus
from models.trade_plan import TradePlan


class FinancialLayer:
    """Client interface to the financial execution layer."""

    def __init__(self, base_url: str = "", api_key: str = ""):
        self.base_url = base_url
        self.api_key = api_key

    async def execute_plan(self, plan: TradePlan) -> Position:
        """Send a confirmed trade plan to the financial layer for execution.

        Creates all required orders: entries, stop-loss, take-profits.
        Returns a Position object with initial order states.

        TODO: Replace with real API call to financial layer.
        """
        position_id = str(uuid.uuid4())
        orders: list[OrderState] = []

        # Entry orders
        for i, entry in enumerate(plan.entries):
            orders.append(
                OrderState(
                    order_id=str(uuid.uuid4()),
                    order_type=f"entry_{i + 1}",
                    price=entry.price,
                    status=ExecutionStatus.PLACED,
                )
            )

        # Stop-loss
        orders.append(
            OrderState(
                order_id=str(uuid.uuid4()),
                order_type="stop",
                price=plan.stop_loss,
                status=ExecutionStatus.PLACED,
            )
        )

        # Take-profits
        for tp in plan.take_profits:
            orders.append(
                OrderState(
                    order_id=str(uuid.uuid4()),
                    order_type=tp.label.lower(),
                    price=tp.price,
                    status=ExecutionStatus.PLACED,
                )
            )

        return Position(
            position_id=position_id,
            plan_id=plan.plan_id,
            asset=plan.asset,
            side=plan.side.value,
            status=PositionStatus.PENDING,
            orders=orders,
        )

    async def cancel_orders(self, position_id: str) -> dict[str, Any]:
        """Cancel all orders for a position.

        TODO: Replace with real API call.
        """
        return {"position_id": position_id, "status": "cancelled", "cancelled_orders": 0}

    async def modify_stop(self, position_id: str, new_price: float) -> dict[str, Any]:
        """Move stop-loss for an existing position.

        TODO: Replace with real API call.
        """
        return {"position_id": position_id, "new_stop": new_price, "status": "modified"}

    async def partial_close(self, position_id: str, close_pct: float) -> dict[str, Any]:
        """Partially close a position.

        TODO: Replace with real API call.
        """
        return {
            "position_id": position_id,
            "closed_pct": close_pct,
            "status": "partial_close",
        }

    async def get_position_state(self, position_id: str) -> dict[str, Any]:
        """Get current position state from the financial layer.

        TODO: Replace with real API call.
        """
        return {
            "position_id": position_id,
            "status": "open",
            "unrealized_pnl": 0.0,
        }

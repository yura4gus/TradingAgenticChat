"""Financial layer interface.

Chat = control plane (analysis, plan, confirm, monitor).
Financial layer = execution + accounting (orders, balances, PnL).

This module defines the interface between the two layers.
In production: HTTP client calling the financial layer API.
"""

from __future__ import annotations

import uuid
from typing import Any

from logging_config import get_logger
from models.position import ExecutionStatus, OrderState, Position, PositionStatus
from models.trade_plan import TradePlan

logger = get_logger(__name__)


class FinancialLayerError(Exception):
    """Raised when a financial layer operation fails."""


class FinancialLayer:
    """Client interface to the financial execution layer.

    All public methods validate inputs and wrap errors in
    FinancialLayerError so callers get actionable messages.
    """

    def __init__(self, base_url: str = "", api_key: str = ""):
        self.base_url = base_url
        self.api_key = api_key

    async def execute_plan(self, plan: TradePlan) -> Position:
        """Send a confirmed trade plan to the financial layer for execution.

        Creates all required orders: entries, stop-loss, take-profits.
        Returns a Position object with initial order states.

        Raises:
            FinancialLayerError: If plan validation fails or execution errors.
        """
        # Validate plan has minimum required data
        if not plan.entries:
            raise FinancialLayerError("Trade plan has no entry orders.")
        if plan.stop_loss <= 0:
            raise FinancialLayerError("Trade plan has no valid stop-loss.")
        if not plan.asset:
            raise FinancialLayerError("Trade plan has no asset specified.")

        try:
            position_id = str(uuid.uuid4())
            orders: list[OrderState] = []

            # Entry orders
            for i, entry in enumerate(plan.entries):
                if entry.price <= 0:
                    logger.warning("Skipping entry %d with invalid price: %s", i, entry.price)
                    continue
                orders.append(
                    OrderState(
                        order_id=str(uuid.uuid4()),
                        order_type=f"entry_{i + 1}",
                        price=entry.price,
                        status=ExecutionStatus.PLACED,
                    )
                )

            if not orders:
                raise FinancialLayerError("No valid entry orders after validation.")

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
                if tp.price <= 0:
                    logger.warning("Skipping take-profit with invalid price: %s", tp.price)
                    continue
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
        except FinancialLayerError:
            raise
        except Exception as exc:
            logger.error("execute_plan failed: %s", exc, exc_info=True)
            raise FinancialLayerError(f"Execution failed: {exc}") from exc

    async def cancel_orders(self, position_id: str) -> dict[str, Any]:
        """Cancel all orders for a position.

        Raises:
            FinancialLayerError: If position_id is invalid.
        """
        if not position_id:
            raise FinancialLayerError("Missing position_id for cancel_orders.")

        try:
            # TODO: Replace with real API call
            return {"position_id": position_id, "status": "cancelled", "cancelled_orders": 0}
        except Exception as exc:
            logger.error("cancel_orders failed for %s: %s", position_id, exc, exc_info=True)
            raise FinancialLayerError(f"Cancel failed: {exc}") from exc

    async def modify_stop(self, position_id: str, new_price: float) -> dict[str, Any]:
        """Move stop-loss for an existing position.

        Raises:
            FinancialLayerError: If inputs are invalid.
        """
        if not position_id:
            raise FinancialLayerError("Missing position_id for modify_stop.")
        if new_price <= 0:
            raise FinancialLayerError(f"Invalid stop price: {new_price}")

        try:
            # TODO: Replace with real API call
            return {"position_id": position_id, "new_stop": new_price, "status": "modified"}
        except Exception as exc:
            logger.error("modify_stop failed for %s: %s", position_id, exc, exc_info=True)
            raise FinancialLayerError(f"Modify stop failed: {exc}") from exc

    async def partial_close(self, position_id: str, close_pct: float) -> dict[str, Any]:
        """Partially close a position.

        Raises:
            FinancialLayerError: If inputs are invalid.
        """
        if not position_id:
            raise FinancialLayerError("Missing position_id for partial_close.")
        if not (0 < close_pct <= 100):
            raise FinancialLayerError(f"Invalid close percentage: {close_pct}")

        try:
            # TODO: Replace with real API call
            return {
                "position_id": position_id,
                "closed_pct": close_pct,
                "status": "partial_close",
            }
        except Exception as exc:
            logger.error("partial_close failed for %s: %s", position_id, exc, exc_info=True)
            raise FinancialLayerError(f"Partial close failed: {exc}") from exc

    async def get_position_state(self, position_id: str) -> dict[str, Any]:
        """Get current position state from the financial layer.

        Raises:
            FinancialLayerError: If position_id is invalid.
        """
        if not position_id:
            raise FinancialLayerError("Missing position_id for get_position_state.")

        try:
            # TODO: Replace with real API call
            return {
                "position_id": position_id,
                "status": "open",
                "unrealized_pnl": 0.0,
            }
        except Exception as exc:
            logger.error(
                "get_position_state failed for %s: %s", position_id, exc, exc_info=True,
            )
            raise FinancialLayerError(f"Get position state failed: {exc}") from exc

"""Tests for execution/financial_layer.py — error scenarios and edge cases.

Complements test_financial_layer.py by covering:
- Network failures and retries
- Partial fills and edge cases
- Concurrent execution safety
- HTTP transport error handling
"""

from __future__ import annotations

import asyncio

import httpx
import pytest

from execution.financial_layer import FinancialLayer, FinancialLayerError
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan


def _make_plan(**overrides) -> TradePlan:
    defaults = {
        "plan_id": "err-plan-1",
        "asset": "BTC",
        "side": OrderSide.BUY,
        "timeframe": "4h",
        "allocation_pct": 5.0,
        "allocation_risk_units": 1.0,
        "entries": [EntryOrder(price=60000.0, size_pct=100.0)],
        "stop_loss": 58000.0,
        "take_profits": [
            TakeProfitLevel(price=65000.0, close_pct=100.0, label="TP1"),
        ],
        "expected_rr": 2.0,
        "thesis": "Test",
        "invalidation": "Below 58k",
        "cancel_conditions": [],
        "snapshot_id": "snap-err",
    }
    defaults.update(overrides)
    return TradePlan(**defaults)


# ── Network Error Scenarios ──────────────────────────────────────────


class TestNetworkErrors:
    async def test_connection_error_wrapped(self):
        """Network connection failure wraps as FinancialLayerError."""

        async def handler(_req: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Connection refused")

        layer = FinancialLayer(
            base_url="https://execution.test",
            client=httpx.AsyncClient(
                transport=httpx.MockTransport(handler),
                base_url="https://execution.test",
            ),
        )
        with pytest.raises(FinancialLayerError, match="request failed"):
            await layer.execute_plan(_make_plan())
        await layer.close()

    async def test_timeout_error_wrapped(self):
        """HTTP timeout wraps as FinancialLayerError."""

        async def handler(_req: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("Read timed out")

        layer = FinancialLayer(
            base_url="https://execution.test",
            client=httpx.AsyncClient(
                transport=httpx.MockTransport(handler),
                base_url="https://execution.test",
            ),
        )
        with pytest.raises(FinancialLayerError, match="request failed"):
            await layer.cancel_orders("pos-1")
        await layer.close()

    async def test_non_json_response(self):
        """Non-JSON response wraps as FinancialLayerError."""

        async def handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text="not json")

        layer = FinancialLayer(
            base_url="https://execution.test",
            client=httpx.AsyncClient(
                transport=httpx.MockTransport(handler),
                base_url="https://execution.test",
            ),
        )
        with pytest.raises(FinancialLayerError):
            await layer.get_position_state("pos-1")
        await layer.close()

    async def test_json_array_response_rejected(self):
        """JSON array (non-object) response wraps as FinancialLayerError."""

        async def handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=[{"id": 1}])

        layer = FinancialLayer(
            base_url="https://execution.test",
            client=httpx.AsyncClient(
                transport=httpx.MockTransport(handler),
                base_url="https://execution.test",
            ),
        )
        with pytest.raises(FinancialLayerError, match="non-object"):
            await layer.modify_stop("pos-1", 55000.0)
        await layer.close()

    async def test_4xx_error_wrapped(self):
        """Client errors (4xx) wrap as FinancialLayerError."""

        async def handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(422, json={"error": "invalid plan"})

        layer = FinancialLayer(
            base_url="https://execution.test",
            client=httpx.AsyncClient(
                transport=httpx.MockTransport(handler),
                base_url="https://execution.test",
            ),
        )
        with pytest.raises(FinancialLayerError, match="request failed"):
            await layer.execute_plan(_make_plan())
        await layer.close()


# ── Base URL Not Configured ──────────────────────────────────────────


class TestNoBaseUrl:
    async def test_request_without_base_url_raises(self):
        layer = FinancialLayer()
        with pytest.raises(FinancialLayerError, match="base URL is not configured"):
            await layer._request("GET", "/test")

    async def test_execute_falls_back_to_simulation(self):
        """Without base_url, execute_plan uses simulation mode."""
        layer = FinancialLayer()
        pos = await layer.execute_plan(_make_plan())
        assert pos.position_id
        assert pos.asset == "BTC"

    async def test_cancel_falls_back_to_simulation(self):
        layer = FinancialLayer()
        result = await layer.cancel_orders("pos-sim")
        assert result["status"] == "cancelled"


# ── Edge Cases in Simulation Mode ────────────────────────────────────


class TestSimulationEdgeCases:
    async def test_single_entry_single_tp(self):
        layer = FinancialLayer()
        plan = _make_plan(
            entries=[EntryOrder(price=60000.0, size_pct=100.0)],
            take_profits=[TakeProfitLevel(price=65000.0, close_pct=100.0, label="TP1")],
        )
        pos = await layer.execute_plan(plan)
        # 1 entry + 1 stop + 1 TP = 3 orders
        assert len(pos.orders) == 3

    async def test_many_entries_many_tps(self):
        layer = FinancialLayer()
        plan = _make_plan(
            entries=[
                EntryOrder(price=60000.0 - i * 500, size_pct=20.0)
                for i in range(5)
            ],
            take_profits=[
                TakeProfitLevel(price=65000.0 + i * 1000, close_pct=20.0, label=f"TP{i + 1}")
                for i in range(5)
            ],
        )
        pos = await layer.execute_plan(plan)
        # 5 entries + 1 stop + 5 TPs = 11 orders
        assert len(pos.orders) == 11

    async def test_sell_side_plan(self):
        layer = FinancialLayer()
        plan = _make_plan(side=OrderSide.SELL)
        pos = await layer.execute_plan(plan)
        assert pos.side == "sell"

    async def test_negative_stop_loss_rejected(self):
        layer = FinancialLayer()
        plan = _make_plan(stop_loss=-100.0)
        with pytest.raises(FinancialLayerError, match="no valid stop-loss"):
            await layer.execute_plan(plan)


# ── Concurrent Execution ─────────────────────────────────────────────


class TestConcurrentExecution:
    async def test_parallel_executions_get_unique_positions(self):
        """Concurrent execute_plan calls should produce unique position IDs."""
        layer = FinancialLayer()
        plans = [_make_plan(plan_id=f"plan-{i}") for i in range(5)]

        positions = await asyncio.gather(
            *[layer.execute_plan(p) for p in plans]
        )

        position_ids = [p.position_id for p in positions]
        assert len(set(position_ids)) == 5  # all unique

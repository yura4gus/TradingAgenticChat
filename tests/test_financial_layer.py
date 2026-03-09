"""Tests for execution/financial_layer.py — FinancialLayer interface."""

from __future__ import annotations

import httpx
import pytest

from execution.financial_layer import FinancialLayer, FinancialLayerError
from models.position import ExecutionStatus, PositionStatus
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan


def _make_plan(**overrides) -> TradePlan:
    """Build a minimal valid TradePlan with optional overrides."""
    defaults = {
        "plan_id": "test-plan-1",
        "asset": "ETH",
        "side": OrderSide.BUY,
        "timeframe": "4h",
        "allocation_pct": 5.0,
        "allocation_risk_units": 1.0,
        "entries": [EntryOrder(price=3200.0, size_pct=100.0)],
        "stop_loss": 3000.0,
        "take_profits": [
            TakeProfitLevel(price=3500.0, close_pct=50.0, label="TP1"),
            TakeProfitLevel(price=3800.0, close_pct=50.0, label="TP2"),
        ],
        "expected_rr": 2.5,
        "thesis": "Test trade",
        "invalidation": "If price breaks below 3000",
        "cancel_conditions": ["news event"],
        "snapshot_id": "snap-1",
    }
    defaults.update(overrides)
    return TradePlan(**defaults)


@pytest.fixture
def layer():
    return FinancialLayer()


# ── execute_plan ──────────────────────────────────────────────────────


class TestExecutePlan:
    async def test_creates_position_with_orders(self, layer: FinancialLayer):
        plan = _make_plan()
        position = await layer.execute_plan(plan)

        assert position.asset == "ETH"
        assert position.side == "buy"
        assert position.status == PositionStatus.PENDING
        assert position.plan_id == "test-plan-1"
        assert position.position_id  # UUID generated

        # 1 entry + 1 stop + 2 TPs = 4 orders
        assert len(position.orders) == 4

        order_types = [o.order_type for o in position.orders]
        assert "entry_1" in order_types
        assert "stop" in order_types
        assert "tp1" in order_types
        assert "tp2" in order_types

        for order in position.orders:
            assert order.status == ExecutionStatus.PLACED
            assert order.order_id  # UUID generated

    async def test_multiple_entries(self, layer: FinancialLayer):
        plan = _make_plan(
            entries=[
                EntryOrder(price=3200.0, size_pct=60.0),
                EntryOrder(price=3100.0, size_pct=40.0),
            ],
        )
        position = await layer.execute_plan(plan)

        entry_orders = [o for o in position.orders if o.order_type.startswith("entry")]
        assert len(entry_orders) == 2
        assert entry_orders[0].price == 3200.0
        assert entry_orders[1].price == 3100.0

    async def test_skips_invalid_entry_prices(self, layer: FinancialLayer):
        plan = _make_plan(
            entries=[
                EntryOrder(price=3200.0, size_pct=60.0),
                EntryOrder(price=0.0, size_pct=40.0),
            ],
        )
        position = await layer.execute_plan(plan)

        entry_orders = [o for o in position.orders if o.order_type.startswith("entry")]
        assert len(entry_orders) == 1
        assert entry_orders[0].price == 3200.0

    async def test_skips_invalid_tp_prices(self, layer: FinancialLayer):
        plan = _make_plan(
            take_profits=[
                TakeProfitLevel(price=3500.0, close_pct=50.0, label="TP1"),
                TakeProfitLevel(price=0.0, close_pct=50.0, label="TP2"),
            ],
        )
        position = await layer.execute_plan(plan)

        tp_orders = [o for o in position.orders if o.order_type.startswith("tp")]
        assert len(tp_orders) == 1

    async def test_error_no_entries(self, layer: FinancialLayer):
        plan = _make_plan(entries=[])
        with pytest.raises(FinancialLayerError, match="no entry orders"):
            await layer.execute_plan(plan)

    async def test_error_no_stop_loss(self, layer: FinancialLayer):
        plan = _make_plan(stop_loss=0.0)
        with pytest.raises(FinancialLayerError, match="no valid stop-loss"):
            await layer.execute_plan(plan)

    async def test_error_no_asset(self, layer: FinancialLayer):
        plan = _make_plan(asset="")
        with pytest.raises(FinancialLayerError, match="no asset"):
            await layer.execute_plan(plan)

    async def test_all_entries_invalid_raises(self, layer: FinancialLayer):
        plan = _make_plan(
            entries=[
                EntryOrder(price=0.0, size_pct=50.0),
                EntryOrder(price=-1.0, size_pct=50.0),
            ],
        )
        with pytest.raises(FinancialLayerError, match="No valid entry"):
            await layer.execute_plan(plan)


# ── cancel_orders ─────────────────────────────────────────────────────


class TestCancelOrders:
    async def test_cancel_returns_result(self, layer: FinancialLayer):
        result = await layer.cancel_orders("pos-123")
        assert result["position_id"] == "pos-123"
        assert result["status"] == "cancelled"

    async def test_cancel_empty_position_id(self, layer: FinancialLayer):
        with pytest.raises(FinancialLayerError, match="Missing position_id"):
            await layer.cancel_orders("")


# ── modify_stop ───────────────────────────────────────────────────────


class TestModifyStop:
    async def test_modify_stop_returns_result(self, layer: FinancialLayer):
        result = await layer.modify_stop("pos-123", 2800.0)
        assert result["new_stop"] == 2800.0
        assert result["status"] == "modified"

    async def test_modify_stop_empty_position_id(self, layer: FinancialLayer):
        with pytest.raises(FinancialLayerError, match="Missing position_id"):
            await layer.modify_stop("", 2800.0)

    async def test_modify_stop_invalid_price(self, layer: FinancialLayer):
        with pytest.raises(FinancialLayerError, match="Invalid stop price"):
            await layer.modify_stop("pos-123", 0.0)

    async def test_modify_stop_negative_price(self, layer: FinancialLayer):
        with pytest.raises(FinancialLayerError, match="Invalid stop price"):
            await layer.modify_stop("pos-123", -100.0)


# ── partial_close ─────────────────────────────────────────────────────


class TestPartialClose:
    async def test_partial_close_returns_result(self, layer: FinancialLayer):
        result = await layer.partial_close("pos-123", 50.0)
        assert result["closed_pct"] == 50.0
        assert result["status"] == "partial_close"

    async def test_partial_close_empty_position_id(self, layer: FinancialLayer):
        with pytest.raises(FinancialLayerError, match="Missing position_id"):
            await layer.partial_close("", 50.0)

    async def test_partial_close_zero_pct(self, layer: FinancialLayer):
        with pytest.raises(FinancialLayerError, match="Invalid close percentage"):
            await layer.partial_close("pos-123", 0.0)

    async def test_partial_close_over_100(self, layer: FinancialLayer):
        with pytest.raises(FinancialLayerError, match="Invalid close percentage"):
            await layer.partial_close("pos-123", 101.0)

    async def test_partial_close_100_is_valid(self, layer: FinancialLayer):
        result = await layer.partial_close("pos-123", 100.0)
        assert result["closed_pct"] == 100.0


# ── get_position_state ────────────────────────────────────────────────


class TestGetPositionState:
    async def test_get_state_returns_result(self, layer: FinancialLayer):
        result = await layer.get_position_state("pos-123")
        assert result["position_id"] == "pos-123"
        assert result["status"] == "open"
        assert "unrealized_pnl" in result

    async def test_get_state_empty_position_id(self, layer: FinancialLayer):
        with pytest.raises(FinancialLayerError, match="Missing position_id"):
            await layer.get_position_state("")


class TestFinancialLayerHttpMode:
    async def test_execute_plan_over_http(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            assert request.method == "POST"
            assert request.url.path == "/execute"
            payload = {
                "position": {
                    "position_id": "pos-http-1",
                    "plan_id": "test-plan-1",
                    "asset": "ETH",
                    "side": "buy",
                    "status": "pending",
                    "orders": [
                        {
                            "order_id": "o1",
                            "order_type": "entry_1",
                            "price": 3200.0,
                            "status": "placed",
                        }
                    ],
                }
            }
            return httpx.Response(200, json=payload)

        layer = FinancialLayer(
            base_url="https://execution.test",
            client=httpx.AsyncClient(
                transport=httpx.MockTransport(handler), base_url="https://execution.test"
            ),
        )
        position = await layer.execute_plan(_make_plan())
        assert position.position_id == "pos-http-1"
        await layer.close()

    async def test_modify_stop_over_http(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/positions/pos-123/stop"
            return httpx.Response(
                200, json={"position_id": "pos-123", "new_stop": 2800.0, "status": "modified"}
            )

        layer = FinancialLayer(
            base_url="https://execution.test",
            client=httpx.AsyncClient(
                transport=httpx.MockTransport(handler), base_url="https://execution.test"
            ),
        )
        result = await layer.modify_stop("pos-123", 2800.0)
        assert result["status"] == "modified"
        await layer.close()

    async def test_http_errors_are_wrapped(self):
        async def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(500, json={"error": "boom"})

        layer = FinancialLayer(
            base_url="https://execution.test",
            client=httpx.AsyncClient(
                transport=httpx.MockTransport(handler), base_url="https://execution.test"
            ),
        )
        with pytest.raises(FinancialLayerError, match="Financial layer request failed"):
            await layer.cancel_orders("pos-123")
        await layer.close()

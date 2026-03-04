"""Tests for mock scenarios — comprehensive test data for all use cases."""

import pytest

from mock.scenarios import MockScenarios


@pytest.fixture
def mock():
    return MockScenarios(asset="ETH")


@pytest.fixture
def btc_mock():
    return MockScenarios(asset="BTC")


# ---------------------------------------------------------------------------
# Trade plan
# ---------------------------------------------------------------------------


def test_trade_plan(mock):
    plan = mock.trade_plan()
    assert plan.asset == "ETH"
    assert plan.side.value == "buy"
    assert len(plan.entries) == 2
    assert len(plan.take_profits) == 3
    assert plan.stop_loss > 0
    assert plan.expected_rr == 2.5
    assert plan.thesis
    assert plan.invalidation
    assert len(plan.cancel_conditions) == 4


def test_trade_plan_btc(btc_mock):
    plan = btc_mock.trade_plan()
    assert plan.asset == "BTC"
    assert plan.entries[0].price > 60000


# ---------------------------------------------------------------------------
# Position
# ---------------------------------------------------------------------------


def test_position(mock):
    pos = mock.position()
    assert pos.asset == "ETH"
    assert pos.status.value == "open"
    assert pos.unrealized_pnl > 0  # slightly profitable
    assert len(pos.orders) == 4
    assert pos.risk_warnings
    assert pos.suggestions


def test_position_from_plan(mock):
    plan = mock.trade_plan()
    pos = mock.position(plan)
    assert pos.plan_id == plan.plan_id


# ---------------------------------------------------------------------------
# Confirm data
# ---------------------------------------------------------------------------


def test_confirm_data(mock):
    data = mock.confirm_data()
    assert data.asset == "ETH"
    assert data.side == "buy"
    assert data.entry_price > 0
    assert data.stop_loss > 0
    assert len(data.take_profits) == 3
    assert data.allocation_pct > 0
    assert data.risk_reward == 2.5


def test_confirm_data_from_plan(mock):
    plan = mock.trade_plan()
    data = mock.confirm_data(plan)
    assert data.plan_id == plan.plan_id


# ---------------------------------------------------------------------------
# Trade receipt
# ---------------------------------------------------------------------------


def test_trade_receipt(mock):
    receipt = mock.trade_receipt()
    assert receipt.asset == "ETH"
    assert receipt.avg_fill_price > 0
    assert receipt.filled_qty > 0
    assert receipt.total_cost_usd > 0
    assert receipt.stop_loss > 0
    assert len(receipt.take_profits) == 3
    assert len(receipt.review_conditions) == 3


# ---------------------------------------------------------------------------
# Risk warning
# ---------------------------------------------------------------------------


def test_risk_warning(mock):
    warning = mock.risk_warning()
    assert warning.asset == "ETH"
    assert warning.severity in ("warning", "critical")
    assert warning.title
    assert warning.description
    assert len(warning.suggested_actions) == 4


# ---------------------------------------------------------------------------
# Compare data
# ---------------------------------------------------------------------------


def test_compare_data(mock):
    data = mock.compare_data()
    assert data.asset_a.symbol == "ETH"
    assert data.asset_b.symbol == "SOL"
    assert data.conclusion
    assert len(data.better_for_style) == 3


# ---------------------------------------------------------------------------
# Decision trace
# ---------------------------------------------------------------------------


def test_decision_trace(mock):
    trace = mock.decision_trace()
    assert trace.asset == "ETH"
    assert trace.decision == "BUY"
    assert trace.confidence == 78
    assert len(trace.signals) == 6
    assert len(trace.critical_factors) == 3
    assert len(trace.risk_flags) == 3


def test_decision_trace_with_plan(mock):
    plan = mock.trade_plan()
    trace = mock.decision_trace(plan)
    assert trace.plan_id == plan.plan_id


# ---------------------------------------------------------------------------
# Idea card
# ---------------------------------------------------------------------------


def test_idea_data(mock):
    idea = mock.idea_data()
    assert idea.asset == "ETH"
    assert idea.side == "buy"
    assert idea.entry_price > 0
    assert idea.stop_loss > 0
    assert idea.take_profit > 0
    assert idea.confidence > 0
    assert idea.thesis
    assert len(idea.tags) == 3


# ---------------------------------------------------------------------------
# Orders status
# ---------------------------------------------------------------------------


def test_orders_status(mock):
    orders = mock.orders_status()
    assert orders.asset == "ETH"
    assert len(orders.orders) == 3
    assert orders.total_pending == 2
    assert orders.total_filled == 1
    assert orders.avg_fill_price > 0


# ---------------------------------------------------------------------------
# Cross-asset consistency
# ---------------------------------------------------------------------------


def test_different_assets():
    """All asset mocks should produce valid data."""
    for asset in ["BTC", "ETH", "SOL", "BNB", "ARB"]:
        m = MockScenarios(asset=asset)
        plan = m.trade_plan()
        assert plan.asset == asset

        pos = m.position(plan)
        assert pos.asset == asset

        idea = m.idea_data()
        assert idea.asset == asset

        orders = m.orders_status()
        assert orders.asset == asset

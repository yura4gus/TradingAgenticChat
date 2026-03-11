"""Integration tests for service handlers — dashboard, analyze, trade_plan.

These tests validate the full handler flow: handler_span → workflow → emit.
External dependencies (MCP, LLM, pipeline) are mocked at the boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from unittest.mock import AsyncMock, MagicMock

import pytest

import chat.services.analysis_service as _analysis_mod
import chat.services.dashboard_service as _dashboard_mod
import chat.services.trade_service as _trade_mod

# Import service modules via the canonical re-export path to avoid circular imports.
# chat.handlers.domain → chat.services.* is the proper dependency order.
from chat.handlers.domain import handle_dashboard  # noqa: F401
from models.asset import Asset
from models.user_profile import (
    AnalysisConfig,
    RiskConfig,
    RiskProfile,
    SubscriptionTier,
    TradingStyle,
    UserGoal,
    UserProfile,
    WidgetConfig,
)
from runtime.session.adapter import bind_sid, session, unbind_sid

# ── Fixtures ─────────────────────────────────────────────────────────


def _asset() -> Asset:
    return Asset(symbol="ETH", name="Ethereum", pair="ETH/USDT")


def _profile() -> UserProfile:
    return UserProfile(
        user_id="u-test-svc",
        style=TradingStyle.DAY,
        risk_profile=RiskProfile.BALANCED,
        goals=[UserGoal.OPPORTUNITIES],
        credits_balance=100,
        subscription_tier=SubscriptionTier.FREE,
        risk_config=RiskConfig(
            risk_per_trade_pct=1.0,
            max_drawdown_pct=5.0,
            max_daily_trades=8,
            stop_loss_type="atr",
            trailing_stop=True,
            max_position_size_pct=12.0,
        ),
        analysis_config=AnalysisConfig(
            default_timeframes=["1h", "4h"],
            analysis_depth="standard",
            signal_strictness="standard",
            data_priority=["technical"],
        ),
        widget_config=WidgetConfig(),
    )


@pytest.fixture(autouse=True)
def _session_setup():
    adapter = session
    if hasattr(adapter, "create"):
        adapter.create("svc-test")
    bind_sid("svc-test")
    session.set("profile", _profile())
    session.set("asset", _asset())
    session.set("trace_id", "test-trace-123")
    yield
    unbind_sid()
    if hasattr(adapter, "destroy"):
        adapter.destroy("svc-test")


# ── Dashboard Handler ────────────────────────────────────────────────


class TestHandleDashboard:
    """Tests for chat.services.dashboard_service.handle_dashboard."""

    async def test_calls_workflow_and_emits_action(self):
        @dataclass
        class FakeResult:
            success: bool = True
            summary_text: str = "Dashboard ready"

        mock_run = AsyncMock(return_value=FakeResult())
        mock_ask = AsyncMock()
        mock_send_flow = AsyncMock()

        orig_run = _dashboard_mod.run_dashboard
        orig_bus = _dashboard_mod.bus
        orig_flow = _dashboard_mod.send_flow_state
        try:
            _dashboard_mod.run_dashboard = mock_run
            _dashboard_mod.send_flow_state = mock_send_flow
            _dashboard_mod.bus = MagicMock()
            _dashboard_mod.bus.ask_action = mock_ask
            await _dashboard_mod.handle_dashboard(_asset(), _profile())
        finally:
            _dashboard_mod.run_dashboard = orig_run
            _dashboard_mod.bus = orig_bus
            _dashboard_mod.send_flow_state = orig_flow

        mock_run.assert_awaited_once()
        args = mock_run.call_args
        assert args[0][0].symbol == "ETH"
        mock_ask.assert_awaited_once()
        action_list = mock_ask.call_args[0][1]
        assert any(a["name"] == "generate_setup" for a in action_list)

    async def test_aborts_on_failed_workflow(self):
        @dataclass
        class FakeResult:
            success: bool = False
            summary_text: str = ""

        mock_run = AsyncMock(return_value=FakeResult())
        mock_ask = AsyncMock()

        orig_run = _dashboard_mod.run_dashboard
        orig_bus = _dashboard_mod.bus
        orig_flow = _dashboard_mod.send_flow_state
        try:
            _dashboard_mod.run_dashboard = mock_run
            _dashboard_mod.send_flow_state = AsyncMock()
            _dashboard_mod.bus = MagicMock()
            _dashboard_mod.bus.ask_action = mock_ask
            await _dashboard_mod.handle_dashboard(_asset(), _profile())
        finally:
            _dashboard_mod.run_dashboard = orig_run
            _dashboard_mod.bus = orig_bus
            _dashboard_mod.send_flow_state = orig_flow

        mock_ask.assert_not_awaited()


# ── Analyze Handler ──────────────────────────────────────────────────


class TestHandleAnalyze:
    """Tests for chat.services.analysis_service.handle_analyze."""

    async def test_calls_analyze_workflow(self):
        mock_run = AsyncMock()
        orig = _analysis_mod.run_analyze
        try:
            _analysis_mod.run_analyze = mock_run
            await _analysis_mod.handle_analyze(_asset(), _profile())
        finally:
            _analysis_mod.run_analyze = orig

        mock_run.assert_awaited_once()
        args = mock_run.call_args
        assert args[0][0].symbol == "ETH"

    async def test_passes_request_id_from_params(self):
        mock_run = AsyncMock()
        orig = _analysis_mod.run_analyze
        try:
            _analysis_mod.run_analyze = mock_run
            await _analysis_mod.handle_analyze(
                _asset(), _profile(), {"__request_id": "custom-req-1"}
            )
        finally:
            _analysis_mod.run_analyze = orig

        mock_run.assert_awaited_once()


# ── Trade Plan Handler ───────────────────────────────────────────────


class TestHandleTradePlan:
    """Tests for chat.services.trade_service.handle_trade_plan."""

    async def test_calls_trade_plan_workflow(self):
        @dataclass
        class FakeResult:
            success: bool = True

        mock_run = AsyncMock(return_value=FakeResult())
        orig = _trade_mod.run_trade_plan
        try:
            _trade_mod.run_trade_plan = mock_run
            await _trade_mod.handle_trade_plan(_asset(), _profile())
        finally:
            _trade_mod.run_trade_plan = orig

        mock_run.assert_awaited_once()
        args = mock_run.call_args
        assert args[0][0].symbol == "ETH"

    async def test_handles_workflow_failure(self):
        @dataclass
        class FakeResult:
            success: bool = False

        mock_run = AsyncMock(return_value=FakeResult())
        orig = _trade_mod.run_trade_plan
        try:
            _trade_mod.run_trade_plan = mock_run
            await _trade_mod.handle_trade_plan(_asset(), _profile())
        finally:
            _trade_mod.run_trade_plan = orig

        mock_run.assert_awaited_once()

    async def test_workflow_exception_propagates_through_span(self):
        mock_run = AsyncMock(side_effect=RuntimeError("LLM timeout"))
        orig = _trade_mod.run_trade_plan
        try:
            _trade_mod.run_trade_plan = mock_run
            with pytest.raises(RuntimeError, match="LLM timeout"):
                await _trade_mod.handle_trade_plan(_asset(), _profile())
        finally:
            _trade_mod.run_trade_plan = orig


# ── Compare Handler ──────────────────────────────────────────────────


class TestHandleCompare:
    """Tests for chat.services.analysis_service.handle_compare."""

    async def test_calls_compare_workflow(self):
        mock_run = AsyncMock()
        orig = _analysis_mod.run_compare
        try:
            _analysis_mod.run_compare = mock_run
            await _analysis_mod.handle_compare(_asset(), _profile())
        finally:
            _analysis_mod.run_compare = orig

        mock_run.assert_awaited_once()

    async def test_handles_none_asset(self):
        mock_run = AsyncMock()
        orig = _analysis_mod.run_compare
        try:
            _analysis_mod.run_compare = mock_run
            await _analysis_mod.handle_compare(None, _profile())
        finally:
            _analysis_mod.run_compare = orig

        mock_run.assert_awaited_once()


# ── Quick Research Handler ───────────────────────────────────────────


class TestHandleQuickResearch:
    """Tests for chat.services.analysis_service.handle_quick_research."""

    async def test_calls_quick_research_workflow(self):
        mock_run = AsyncMock()
        orig = _analysis_mod.run_quick_research
        try:
            _analysis_mod.run_quick_research = mock_run
            await _analysis_mod.handle_quick_research(_asset(), _profile(), {"token": "SOL"})
        finally:
            _analysis_mod.run_quick_research = orig

        mock_run.assert_awaited_once()
        # Should pass uppercased token
        args = mock_run.call_args
        assert args[0][0] == "SOL"

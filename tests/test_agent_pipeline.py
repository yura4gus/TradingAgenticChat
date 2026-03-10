"""Tests for the Phase 2 agent pipeline: contracts, providers, orchestrator, pipeline."""

from __future__ import annotations

import asyncio

from agents.contracts import (
    AgentResult,
    AnalysisContext,
    PipelinePlan,
    PipelineTrace,
    RetryPolicy,
    StageTrace,
    WidgetJob,
)
from agents.planner import PlanBuilder
from agents.router import IntentRouter
from chat.pipeline import ChatPipeline

# ---------------------------------------------------------------------------
# Fake MCP for integration tests
# ---------------------------------------------------------------------------


class _FakeMCP:
    async def get_quick_stats(self, _symbol, **kw):
        await asyncio.sleep(0)
        return {"k": "quick"}

    async def get_market_mood(self, _symbol, **kw):
        await asyncio.sleep(0)
        return {"k": "mood"}

    async def get_flow_pressure(self, _symbol, **kw):
        await asyncio.sleep(0)
        return {"k": "flow"}

    async def get_levels(self, _symbol, **kw):
        await asyncio.sleep(0)
        return {"k": "levels"}

    async def get_indicators(self, _symbol, **kw):
        await asyncio.sleep(0)
        return {"k": "indicators"}

    async def get_whale_tracker(self, _symbol, **kw):
        await asyncio.sleep(0)
        return {"k": "whales"}

    async def get_portfolio_analysis(self, _user_id):
        await asyncio.sleep(0)

        class _Card:
            rebalance_suggestions = []

        return _Card()

    async def get_narrative_pulse(self):
        await asyncio.sleep(0)
        return {"k": "narrative"}


# ---------------------------------------------------------------------------
# Contract tests
# ---------------------------------------------------------------------------


class TestContracts:
    def test_agent_result_status_literal(self):
        r = AgentResult(agent="ta", status="ok", confidence=0.9, data={}, latency_ms=100)
        assert r.status == "ok"
        assert r.fallback_used is False

    def test_agent_result_with_error(self):
        r = AgentResult(
            agent="ta", status="failed", confidence=0, data={}, latency_ms=0, error="timeout"
        )
        assert r.error == "timeout"
        assert r.fallback_used is False

    def test_retry_policy_defaults(self):
        rp = RetryPolicy()
        assert rp.max_retries == 1
        assert rp.backoff_seconds == 0.5
        assert rp.fallback_to_demo is True

    def test_pipeline_plan_has_retry_policy(self):
        plan = PipelinePlan(
            scenario="test",
            route="test",
            parallel_agents=[],
            sequential_agents=[],
            widget_jobs=[],
        )
        assert plan.retry_policy.max_retries == 1

    def test_stage_trace(self):
        st = StageTrace(stage="fetch_levels", status="ok", latency_ms=42)
        assert st.fallback_used is False
        assert st.error is None

    def test_pipeline_trace_add(self):
        pt = PipelineTrace(run_id="abc", scenario="dashboard")
        pt.add(StageTrace(stage="s1", status="ok", latency_ms=10))
        pt.add(StageTrace(stage="s2", status="failed", latency_ms=5, error="oops"))
        assert len(pt.stages) == 2
        assert pt.stages[1].error == "oops"

    def test_analysis_context_merge(self):
        ctx = AnalysisContext(asset="BTC", user_id="u1")
        ctx.merge("technical", {"levels": [1, 2, 3]})
        ctx.merge("sentiment", {"mood": 45})
        assert "technical" in ctx.sections
        assert ctx.sections["sentiment"]["mood"] == 45

    def test_widget_job_optional(self):
        wj = WidgetJob(
            widget_type="X", prompt_id="p1", owner_agent="a", stage_label="l", optional=True
        )
        assert wj.optional is True


# ---------------------------------------------------------------------------
# Router tests
# ---------------------------------------------------------------------------


class TestRouter:
    def test_dashboard_route(self):
        d = IntentRouter().route("dashboard")
        assert d.scenario == "dashboard"

    def test_risk_route(self):
        d = IntentRouter().route("risk")
        assert d.scenario == "risk_overview"

    def test_fallback_route(self):
        d = IntentRouter().route("something random")
        assert d.source == "fallback"


# ---------------------------------------------------------------------------
# Planner tests
# ---------------------------------------------------------------------------


class TestPlanner:
    def test_plan_builder_dashboard_jobs(self):
        plan = PlanBuilder().build("dashboard")
        assert plan.scenario == "dashboard"
        assert len(plan.widget_jobs) >= 6
        assert {j.widget_type for j in plan.widget_jobs} >= {
            "QUICK_STATS",
            "MARKET_MOOD",
            "FLOW_PRESSURE",
            "LEVELS",
            "INDICATORS",
            "WHALE_TRACKER",
        }

    def test_plan_builder_pre_trade_jobs(self):
        plan = PlanBuilder().build("pre_trade")
        assert plan.scenario == "pre_trade"
        assert [j.widget_type for j in plan.widget_jobs] == ["SNAPSHOT", "SETUP", "CONFIRM"]

    def test_plan_builder_quick_research(self):
        plan = PlanBuilder().build("quick_research")
        assert plan.scenario == "quick_research"
        assert len(plan.widget_jobs) == 2

    def test_plan_builder_risk_overview(self):
        plan = PlanBuilder().build("risk_overview")
        assert "execution_decision" in plan.parallel_agents

    def test_plan_builder_unknown_scenario(self):
        plan = PlanBuilder().build("unknown_xyz")
        assert plan.scenario == "unknown_xyz"
        assert plan.widget_jobs == []


# ---------------------------------------------------------------------------
# ChatPipeline integration tests
# ---------------------------------------------------------------------------


class TestChatPipeline:
    def test_dashboard_run(self):
        pipeline = ChatPipeline()
        run = asyncio.run(pipeline.run_dashboard(mcp=_FakeMCP(), asset_symbol="ETH"))
        assert run.run_id
        assert run.scenario == "dashboard"
        assert run.widget_payloads["QUICK_STATS"]["k"] == "quick"
        assert run.widget_payloads["WHALE_TRACKER"]["k"] == "whales"
        # Phase 2: trace is present
        assert run.trace is not None
        assert run.trace.scenario == "dashboard"
        assert len(run.trace.stages) > 0

    def test_quick_research_run(self):
        pipeline = ChatPipeline()
        run = asyncio.run(pipeline.run_quick_research(mcp=_FakeMCP(), asset_symbol="ETH"))
        assert run.run_id
        assert run.widget_payloads["MARKET_MOOD"]["k"] == "mood"
        assert run.widget_payloads["NARRATIVE_PULSE"]["k"] == "narrative"
        assert run.trace is not None

    def test_risk_overview_run(self):
        pipeline = ChatPipeline()
        run = asyncio.run(
            pipeline.run_risk_overview(mcp=_FakeMCP(), asset_symbol="ETH", user_id="u-1")
        )
        assert run.run_id
        assert "PORTFOLIO_ANALYSIS" in run.widget_payloads
        assert run.trace is not None

    def test_stage_metrics_present(self):
        pipeline = ChatPipeline()
        run = asyncio.run(pipeline.run_dashboard(mcp=_FakeMCP(), asset_symbol="BTC"))
        assert "router" in run.stage_metrics_ms
        assert "planner" in run.stage_metrics_ms
        assert "orchestrator" in run.stage_metrics_ms

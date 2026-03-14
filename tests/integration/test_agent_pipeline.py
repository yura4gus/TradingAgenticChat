"""Tests for the Phase 2/3 agent pipeline: contracts, providers, orchestrator, pipeline."""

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
from agents.orchestrator import AgentOrchestrator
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

    async def get_narrative_pulse(self, narrative="Market"):
        await asyncio.sleep(0)
        return {"k": "narrative"}

    async def get_token_onchain(self, _symbol, **kw):
        await asyncio.sleep(0)
        return {"k": "token_safety"}

    async def get_btc_analysis(self, _symbol, **kw):
        await asyncio.sleep(0)
        return {"k": "btc_analysis"}

    async def get_global_feed(self):
        await asyncio.sleep(0)
        return [{"k": "feed_item"}]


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

    def test_plan_builder_sentiment(self):
        plan = PlanBuilder().build("sentiment")
        assert plan.scenario == "sentiment"
        assert len(plan.widget_jobs) == 1
        assert plan.widget_jobs[0].widget_type == "MARKET_MOOD"

    def test_plan_builder_whale_tracker(self):
        plan = PlanBuilder().build("whale_tracker")
        assert plan.scenario == "whale_tracker"
        assert plan.widget_jobs[0].widget_type == "WHALE_TRACKER"

    def test_plan_builder_token_safety(self):
        plan = PlanBuilder().build("token_safety")
        assert plan.scenario == "token_safety"
        assert plan.widget_jobs[0].widget_type == "TOKEN_ONCHAIN"

    def test_plan_builder_narrative(self):
        plan = PlanBuilder().build("narrative")
        assert plan.scenario == "narrative"
        assert plan.widget_jobs[0].widget_type == "NARRATIVE_PULSE"

    def test_plan_builder_daily_alpha(self):
        plan = PlanBuilder().build("daily_alpha")
        assert plan.scenario == "daily_alpha"
        assert len(plan.widget_jobs) == 3
        types = {j.widget_type for j in plan.widget_jobs}
        assert types == {"MARKET_MOOD", "NARRATIVE_PULSE", "GLOBAL_FEED"}

    def test_plan_builder_portfolio(self):
        plan = PlanBuilder().build("portfolio")
        assert plan.scenario == "portfolio"
        assert plan.widget_jobs[0].widget_type == "PORTFOLIO_ANALYSIS"

    def test_plan_builder_btc_analysis(self):
        plan = PlanBuilder().build("btc_analysis")
        assert plan.scenario == "btc_analysis"
        assert plan.widget_jobs[0].widget_type == "BTC_ANALYSIS"

    def test_plan_builder_global_feed(self):
        plan = PlanBuilder().build("global_feed")
        assert plan.scenario == "global_feed"
        assert plan.widget_jobs[0].widget_type == "GLOBAL_FEED"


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

    # -- Single-widget pipeline integration tests --

    def test_sentiment_run(self):
        pipeline = ChatPipeline()
        run = asyncio.run(pipeline.run_sentiment(mcp=_FakeMCP(), asset_symbol="BTC"))
        assert run.scenario == "sentiment"
        assert run.widget_payloads["MARKET_MOOD"]["k"] == "mood"
        assert run.trace is not None

    def test_whale_tracker_run(self):
        pipeline = ChatPipeline()
        run = asyncio.run(pipeline.run_whale_tracker(mcp=_FakeMCP(), asset_symbol="BTC"))
        assert run.scenario == "whale_tracker"
        assert run.widget_payloads["WHALE_TRACKER"]["k"] == "whales"
        assert run.trace is not None

    def test_token_safety_run(self):
        pipeline = ChatPipeline()
        run = asyncio.run(pipeline.run_token_safety(mcp=_FakeMCP(), asset_symbol="BTC"))
        assert run.scenario == "token_safety"
        assert run.widget_payloads["TOKEN_ONCHAIN"]["k"] == "token_safety"

    def test_narrative_run(self):
        pipeline = ChatPipeline()
        run = asyncio.run(pipeline.run_narrative(mcp=_FakeMCP(), asset_symbol="BTC"))
        assert run.scenario == "narrative"
        assert run.widget_payloads["NARRATIVE_PULSE"]["k"] == "narrative"

    def test_daily_alpha_run(self):
        pipeline = ChatPipeline()
        run = asyncio.run(pipeline.run_daily_alpha(mcp=_FakeMCP(), asset_symbol="BTC"))
        assert run.scenario == "daily_alpha"
        assert "MARKET_MOOD" in run.widget_payloads
        assert "NARRATIVE_PULSE" in run.widget_payloads
        assert "GLOBAL_FEED" in run.widget_payloads

    def test_portfolio_run(self):
        pipeline = ChatPipeline()
        run = asyncio.run(pipeline.run_portfolio(mcp=_FakeMCP(), asset_symbol="BTC", user_id="u-1"))
        assert run.scenario == "portfolio"
        assert "PORTFOLIO_ANALYSIS" in run.widget_payloads

    def test_btc_analysis_run(self):
        pipeline = ChatPipeline()
        run = asyncio.run(pipeline.run_btc_analysis(mcp=_FakeMCP(), asset_symbol="BTC"))
        assert run.scenario == "btc_analysis"
        assert run.widget_payloads["BTC_ANALYSIS"]["k"] == "btc_analysis"

    def test_global_feed_run(self):
        pipeline = ChatPipeline()
        run = asyncio.run(pipeline.run_global_feed(mcp=_FakeMCP(), asset_symbol="BTC"))
        assert run.scenario == "global_feed"
        assert run.widget_payloads["GLOBAL_FEED"] is not None


# ---------------------------------------------------------------------------
# AgentOrchestrator unit tests
# ---------------------------------------------------------------------------


class TestAgentOrchestrator:
    def test_unknown_scenario_returns_empty_run(self):
        orch = AgentOrchestrator()
        plan = PlanBuilder().build("nonexistent_xyz")
        run = asyncio.run(orch.execute(plan, mcp=_FakeMCP(), asset_symbol="BTC", run_id="t1"))
        assert run.agent_results == {}
        assert run.widget_payloads == {}

    def test_backward_compat_execute_dashboard(self):
        orch = AgentOrchestrator()
        plan = PlanBuilder().build("dashboard")
        run = asyncio.run(orch.execute_dashboard(plan, _FakeMCP(), "BTC", "r1"))
        assert run.scenario == "dashboard"
        assert "QUICK_STATS" in run.widget_payloads

    def test_backward_compat_execute_quick_research(self):
        orch = AgentOrchestrator()
        plan = PlanBuilder().build("quick_research")
        run = asyncio.run(orch.execute_quick_research(plan, _FakeMCP(), "BTC", "r2"))
        assert run.scenario == "quick_research"

    def test_backward_compat_execute_risk_overview(self):
        orch = AgentOrchestrator()
        plan = PlanBuilder().build("risk_overview")
        run = asyncio.run(orch.execute_risk_overview(plan, _FakeMCP(), "BTC", "u1", "r3"))
        assert run.scenario == "risk_overview"

    def test_build_price_context_none(self):
        assert AgentOrchestrator._build_price_context(None, "BTC") == ""

    def test_build_price_context_dict(self):
        ctx = AgentOrchestrator._build_price_context({"price": 95000.0}, "BTC")
        assert "95,000.00" in ctx
        assert "BTC" in ctx

    def test_build_price_context_object(self):
        class _Stats:
            price = 95000.0
            change_24h_pct = 2.5
            market_cap = 1_800_000_000_000

        ctx = AgentOrchestrator._build_price_context(_Stats(), "BTC")
        assert "95,000.00" in ctx
        assert "+2.5%" in ctx

    def test_build_price_context_empty_dict(self):
        assert AgentOrchestrator._build_price_context({}, "BTC") == ""

    def test_build_price_context_object_no_price(self):
        class _NoPrice:
            price = 0

        assert AgentOrchestrator._build_price_context(_NoPrice(), "BTC") == ""

    def test_backward_compat_execute_pre_trade(self):
        """Cover execute_pre_trade backward-compat shim."""
        orch = AgentOrchestrator()
        plan = PlanBuilder().build("pre_trade")

        class _FakeTradeAgent:
            async def generate_plan(self, snapshot, profile):
                class _P:
                    plan_id = "p1"

                return _P()

        class _FakeProfile:
            pass

        # pre_trade needs snapshot builder — mock it
        import unittest.mock as mock

        async def _fake_snapshot(**kw):
            class _S:
                snapshot_id = "s1"

            return _S()

        with mock.patch("agents.orchestrator.AgentOrchestrator._exec_pre_trade") as m:

            async def _passthrough(plan, **kw):
                from agents.contracts import PipelineRun

                return PipelineRun(
                    run_id=kw["run_id"],
                    scenario="pre_trade",
                    route="pre_trade",
                    agent_results={},
                    widget_payloads={},
                )

            m.side_effect = _passthrough
            run = asyncio.run(
                orch.execute_pre_trade(
                    plan,
                    mcp=_FakeMCP(),
                    asset_symbol="BTC",
                    user_id="u1",
                    timeframes=["1h"],
                    trade_agent=_FakeTradeAgent(),
                    profile=_FakeProfile(),
                    run_id="r4",
                )
            )
            assert run.scenario == "pre_trade"

    def test_safe_call_retry_on_error(self):
        """Verify _safe_call traces failure when coroutine raises."""
        orch = AgentOrchestrator()
        plan = PlanBuilder().build("dashboard")
        plan.retry_policy.max_retries = 0  # no retries
        trace = PipelineTrace(run_id="err", scenario="test")

        async def _failing():
            raise ValueError("boom")

        result = asyncio.run(orch._safe_call("stage_x", plan, _failing(), trace))
        assert result is None
        assert trace.stages[-1].status == "failed"
        assert trace.stages[-1].error == "boom"

    def test_parallel_fetch_with_exception(self):
        """Verify _parallel_fetch handles exceptions in individual tasks."""
        orch = AgentOrchestrator()
        plan = PlanBuilder().build("dashboard")
        trace = PipelineTrace(run_id="pf", scenario="test")

        async def _ok():
            return {"ok": True}

        async def _fail():
            raise RuntimeError("network")

        async def _run():
            return await orch._parallel_fetch(plan, trace, {"good": _ok(), "bad": _fail()})

        results = asyncio.run(_run())
        assert results["good"] == {"ok": True}
        assert results["bad"] is None
        statuses = {s.stage: s.status for s in trace.stages}
        assert statuses["good"] == "ok"
        assert statuses["bad"] == "failed"

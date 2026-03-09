from __future__ import annotations

import asyncio

from agents.planner import PlanBuilder
from chat.pipeline import ChatPipeline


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


def test_plan_builder_dashboard_jobs():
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


def test_plan_builder_pre_trade_jobs():
    plan = PlanBuilder().build("pre_trade")
    assert plan.scenario == "pre_trade"
    assert [j.widget_type for j in plan.widget_jobs] == ["SNAPSHOT", "SETUP", "CONFIRM"]


def test_chat_pipeline_dashboard_run():
    pipeline = ChatPipeline()
    run = asyncio.run(pipeline.run_dashboard(mcp=_FakeMCP(), asset_symbol="ETH"))
    assert run.run_id
    assert run.scenario == "dashboard"
    assert run.widget_payloads["QUICK_STATS"]["k"] == "quick"
    assert run.widget_payloads["WHALE_TRACKER"]["k"] == "whales"


def test_chat_pipeline_quick_research_run():
    pipeline = ChatPipeline()
    run = asyncio.run(pipeline.run_quick_research(mcp=_FakeMCP(), asset_symbol="ETH"))
    assert run.run_id
    assert run.widget_payloads["MARKET_MOOD"]["k"] == "mood"
    assert run.widget_payloads["NARRATIVE_PULSE"]["k"] == "narrative"


def test_chat_pipeline_risk_overview_run():
    pipeline = ChatPipeline()
    run = asyncio.run(
        pipeline.run_risk_overview(mcp=_FakeMCP(), asset_symbol="ETH", user_id="u-1")
    )
    assert run.run_id
    assert "PORTFOLIO_ANALYSIS" in run.widget_payloads

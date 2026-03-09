"""Agent orchestration runtime for scenario plans."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from agents.contracts import AgentResult, PipelinePlan, PipelineRun


class AgentOrchestrator:
    """Execute scenario plans against data providers."""

    async def execute_dashboard(
        self,
        plan: PipelinePlan,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
    ) -> PipelineRun:
        t0 = time.perf_counter()

        # Phase 1: fetch QUICK_STATS first to anchor price for all other widgets
        quick_stats = await mcp.get_quick_stats(asset_symbol)

        # Build price context — handle both QuickStatsCard and raw dict
        if hasattr(quick_stats, "price") and quick_stats.price:
            price_context = (
                f"Current {asset_symbol} price: ${quick_stats.price:,.2f}, "
                f"24h change: {quick_stats.change_24h_pct:+.1f}%, "
                f"market cap: ${quick_stats.market_cap:,.0f}. "
                f"Use this price as the anchor for all levels, flows, and analysis."
            )
        elif isinstance(quick_stats, dict) and quick_stats.get("price"):
            price_context = (
                f"Current {asset_symbol} price: ${quick_stats['price']:,.2f}. "
                f"Use this price as the anchor for all levels, flows, and analysis."
            )
        else:
            price_context = ""

        # Phase 2: fetch remaining widgets in parallel with price context
        (
            market_mood, flow_pressure,
            levels, indicators, whale_tracker,
        ) = await asyncio.gather(
            mcp.get_market_mood(asset_symbol, price_context=price_context),
            mcp.get_flow_pressure(asset_symbol, price_context=price_context),
            mcp.get_levels(asset_symbol, price_context=price_context),
            mcp.get_indicators(asset_symbol, price_context=price_context),
            mcp.get_whale_tracker(asset_symbol, price_context=price_context),
        )

        latency_ms = int((time.perf_counter() - t0) * 1000)

        agent_results = {
            "technical": AgentResult(
                agent="technical",
                status="ok",
                confidence=0.86,
                data={"levels": levels, "indicators": indicators},
                latency_ms=latency_ms,
            ),
            "onchain_flow": AgentResult(
                agent="onchain_flow",
                status="ok",
                confidence=0.84,
                data={
                    "quick_stats": quick_stats,
                    "flow_pressure": flow_pressure,
                    "whale_tracker": whale_tracker,
                },
                latency_ms=latency_ms,
            ),
            "sentiment_news": AgentResult(
                agent="sentiment_news",
                status="ok",
                confidence=0.8,
                data={"market_mood": market_mood},
                latency_ms=latency_ms,
            ),
        }

        widget_payloads = {
            "QUICK_STATS": quick_stats,
            "MARKET_MOOD": market_mood,
            "FLOW_PRESSURE": flow_pressure,
            "LEVELS": levels,
            "INDICATORS": indicators,
            "WHALE_TRACKER": whale_tracker,
        }

        return PipelineRun(
            run_id=run_id,
            scenario=plan.scenario,
            route=plan.route,
            agent_results=agent_results,
            widget_payloads=widget_payloads,
        )

    async def execute_quick_research(
        self,
        plan: PipelinePlan,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
    ) -> PipelineRun:
        t0 = time.perf_counter()
        mood_task = mcp.get_market_mood(asset_symbol)
        narrative_task = mcp.get_narrative_pulse()
        mood, narrative = await asyncio.gather(mood_task, narrative_task)
        latency_ms = int((time.perf_counter() - t0) * 1000)

        result = AgentResult(
            agent="sentiment_news",
            status="ok",
            confidence=0.82,
            data={"market_mood": mood, "narrative_pulse": narrative},
            latency_ms=latency_ms,
        )
        return PipelineRun(
            run_id=run_id,
            scenario=plan.scenario,
            route=plan.route,
            agent_results={"sentiment_news": result},
            widget_payloads={"MARKET_MOOD": mood, "NARRATIVE_PULSE": narrative},
        )

    async def execute_risk_overview(
        self,
        plan: PipelinePlan,
        mcp: Any,
        asset_symbol: str,
        user_id: str,
        run_id: str,
    ) -> PipelineRun:
        t0 = time.perf_counter()
        portfolio_task = mcp.get_portfolio_analysis(user_id)
        portfolio = await portfolio_task
        latency_ms = int((time.perf_counter() - t0) * 1000)

        result = AgentResult(
            agent="execution_decision",
            status="ok",
            confidence=0.8,
            data={"portfolio": portfolio},
            latency_ms=latency_ms,
        )
        return PipelineRun(
            run_id=run_id,
            scenario=plan.scenario,
            route=plan.route,
            agent_results={"execution_decision": result},
            widget_payloads={"PORTFOLIO_ANALYSIS": portfolio},
        )

    async def execute_pre_trade(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        asset_symbol: str,
        user_id: str,
        timeframes: list[str],
        trade_agent: Any,
        profile: Any,
        run_id: str,
    ) -> PipelineRun:
        from context.snapshot import build_snapshot

        t0 = time.perf_counter()
        snapshot = await build_snapshot(
            asset=asset_symbol,
            user_id=user_id,
            timeframes=timeframes,
            mcp=mcp,
        )
        snapshot_ms = int((time.perf_counter() - t0) * 1000)

        t1 = time.perf_counter()
        plan_result = await trade_agent.generate_plan(snapshot, profile)
        decision_ms = int((time.perf_counter() - t1) * 1000)

        agent_results = {
            "coordinator": AgentResult(
                agent="coordinator",
                status="ok",
                confidence=0.84,
                data={"snapshot_id": snapshot.snapshot_id},
                latency_ms=snapshot_ms,
            ),
            "execution_decision": AgentResult(
                agent="execution_decision",
                status="ok",
                confidence=0.82,
                data={"plan_id": plan_result.plan_id},
                latency_ms=decision_ms,
            ),
        }

        return PipelineRun(
            run_id=run_id,
            scenario=plan.scenario,
            route=plan.route,
            agent_results=agent_results,
            widget_payloads={"SNAPSHOT": snapshot, "SETUP": plan_result, "CONFIRM": plan_result},
            stage_metrics_ms={"snapshot": snapshot_ms, "decision": decision_ms},
        )

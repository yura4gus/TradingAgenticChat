"""Agent orchestration runtime for scenario plans.

Phase 2 enhancements:
  - Generic ``execute()`` dispatcher with per-stage tracing
  - Retry/fallback logic per agent stage
  - ``AnalysisContext`` for cross-agent data sharing
  - ``PipelineTrace`` for full observability
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from agents.contracts import (
    AgentResult,
    AnalysisContext,
    PipelinePlan,
    PipelineRun,
    PipelineTrace,
    StageTrace,
)
from logging_config import get_logger

logger = get_logger(__name__)


class AgentOrchestrator:
    """Execute scenario plans against data providers."""

    # -- Generic dispatcher --------------------------------------------------

    async def execute(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
        user_id: str = "",
        timeframes: list[str] | None = None,
        trade_agent: Any = None,
        profile: Any = None,
    ) -> PipelineRun:
        """Route to the correct scenario executor with unified tracing."""
        dispatch = {
            "dashboard": self._exec_dashboard,
            "quick_research": self._exec_quick_research,
            "risk_overview": self._exec_risk_overview,
            "pre_trade": self._exec_pre_trade,
            "sentiment": self._exec_sentiment,
            "whale_tracker": self._exec_whale_tracker,
            "token_safety": self._exec_token_safety,
            "narrative": self._exec_narrative,
            "daily_alpha": self._exec_daily_alpha,
            "portfolio": self._exec_portfolio,
            "btc_analysis": self._exec_btc_analysis,
            "global_feed": self._exec_global_feed,
        }
        handler = dispatch.get(plan.scenario)
        if not handler:
            return PipelineRun(
                run_id=run_id,
                scenario=plan.scenario,
                route=plan.route,
                agent_results={},
                widget_payloads={},
            )
        return await handler(
            plan,
            mcp=mcp,
            asset_symbol=asset_symbol,
            run_id=run_id,
            user_id=user_id,
            timeframes=timeframes or [],
            trade_agent=trade_agent,
            profile=profile,
        )

    # -- Scenario implementations --------------------------------------------

    async def _exec_dashboard(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
        **_kwargs,
    ) -> PipelineRun:
        trace = PipelineTrace(run_id=run_id, scenario="dashboard")
        t0 = time.perf_counter()
        ctx = AnalysisContext(asset=asset_symbol)

        # Phase 1: anchor price via QUICK_STATS
        quick_stats = await self._safe_call(
            "onchain_flow.quick_stats",
            plan,
            mcp.get_quick_stats(asset_symbol),
            trace,
        )
        price_context = self._build_price_context(quick_stats, asset_symbol)
        ctx.price_context = price_context

        # Phase 2: parallel fetch
        results = await self._parallel_fetch(
            plan,
            trace,
            {
                "market_mood": mcp.get_market_mood(asset_symbol, price_context=price_context),
                "flow_pressure": mcp.get_flow_pressure(asset_symbol, price_context=price_context),
                "levels": mcp.get_levels(asset_symbol, price_context=price_context),
                "indicators": mcp.get_indicators(asset_symbol, price_context=price_context),
                "whale_tracker": mcp.get_whale_tracker(asset_symbol, price_context=price_context),
            },
        )

        total_ms = int((time.perf_counter() - t0) * 1000)
        trace.total_ms = total_ms

        agent_results = {
            "technical": AgentResult(
                agent="technical",
                status="ok",
                confidence=0.86,
                data={"levels": results.get("levels"), "indicators": results.get("indicators")},
                latency_ms=total_ms,
            ),
            "onchain_flow": AgentResult(
                agent="onchain_flow",
                status="ok",
                confidence=0.84,
                data={
                    "quick_stats": quick_stats,
                    "flow_pressure": results.get("flow_pressure"),
                    "whale_tracker": results.get("whale_tracker"),
                },
                latency_ms=total_ms,
            ),
            "sentiment_news": AgentResult(
                agent="sentiment_news",
                status="ok",
                confidence=0.8,
                data={"market_mood": results.get("market_mood")},
                latency_ms=total_ms,
            ),
        }

        widget_payloads = {
            "QUICK_STATS": quick_stats,
            "MARKET_MOOD": results.get("market_mood"),
            "FLOW_PRESSURE": results.get("flow_pressure"),
            "LEVELS": results.get("levels"),
            "INDICATORS": results.get("indicators"),
            "WHALE_TRACKER": results.get("whale_tracker"),
        }

        return PipelineRun(
            run_id=run_id,
            scenario=plan.scenario,
            route=plan.route,
            agent_results=agent_results,
            widget_payloads=widget_payloads,
            trace=trace,
        )

    async def _exec_quick_research(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
        **_kwargs,
    ) -> PipelineRun:
        trace = PipelineTrace(run_id=run_id, scenario="quick_research")
        t0 = time.perf_counter()

        results = await self._parallel_fetch(
            plan,
            trace,
            {
                "market_mood": mcp.get_market_mood(asset_symbol),
                "narrative_pulse": mcp.get_narrative_pulse(),
            },
        )

        total_ms = int((time.perf_counter() - t0) * 1000)
        trace.total_ms = total_ms

        result = AgentResult(
            agent="sentiment_news",
            status="ok",
            confidence=0.82,
            data=results,
            latency_ms=total_ms,
        )
        return PipelineRun(
            run_id=run_id,
            scenario=plan.scenario,
            route=plan.route,
            agent_results={"sentiment_news": result},
            widget_payloads={
                "MARKET_MOOD": results.get("market_mood"),
                "NARRATIVE_PULSE": results.get("narrative_pulse"),
            },
            trace=trace,
        )

    async def _exec_risk_overview(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
        user_id: str = "",
        **_kwargs,
    ) -> PipelineRun:
        trace = PipelineTrace(run_id=run_id, scenario="risk_overview")
        t0 = time.perf_counter()

        portfolio = await self._safe_call(
            "execution_decision.portfolio",
            plan,
            mcp.get_portfolio_analysis(user_id),
            trace,
        )

        total_ms = int((time.perf_counter() - t0) * 1000)
        trace.total_ms = total_ms

        result = AgentResult(
            agent="execution_decision",
            status="ok",
            confidence=0.8,
            data={"portfolio": portfolio},
            latency_ms=total_ms,
        )
        return PipelineRun(
            run_id=run_id,
            scenario=plan.scenario,
            route=plan.route,
            agent_results={"execution_decision": result},
            widget_payloads={"PORTFOLIO_ANALYSIS": portfolio},
            trace=trace,
        )

    async def _exec_pre_trade(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
        user_id: str = "",
        timeframes: list[str] | None = None,
        trade_agent: Any = None,
        profile: Any = None,
        **_kwargs,
    ) -> PipelineRun:
        from context.snapshot import build_snapshot

        trace = PipelineTrace(run_id=run_id, scenario="pre_trade")
        t0 = time.perf_counter()

        # Stage 1: snapshot
        snapshot = await self._safe_call(
            "coordinator.snapshot",
            plan,
            build_snapshot(
                asset=asset_symbol, user_id=user_id, timeframes=timeframes or [], mcp=mcp
            ),
            trace,
        )
        snapshot_ms = int((time.perf_counter() - t0) * 1000)

        # Stage 2: trade plan
        t1 = time.perf_counter()
        plan_result = await self._safe_call(
            "execution_decision.plan",
            plan,
            trade_agent.generate_plan(snapshot, profile),
            trace,
        )
        decision_ms = int((time.perf_counter() - t1) * 1000)

        total_ms = int((time.perf_counter() - t0) * 1000)
        trace.total_ms = total_ms

        agent_results = {
            "coordinator": AgentResult(
                agent="coordinator",
                status="ok",
                confidence=0.84,
                data={"snapshot_id": snapshot.snapshot_id if snapshot else ""},
                latency_ms=snapshot_ms,
            ),
            "execution_decision": AgentResult(
                agent="execution_decision",
                status="ok",
                confidence=0.82,
                data={"plan_id": plan_result.plan_id if plan_result else ""},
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
            trace=trace,
        )

    # -- Single-widget scenario implementations --------------------------------

    async def _exec_single_widget(
        self,
        plan: PipelinePlan,
        *,
        run_id: str,
        stage_name: str,
        agent_name: str,
        coro,
        widget_key: str,
    ) -> PipelineRun:
        """Generic single-widget executor: fetch one data source, wrap in PipelineRun."""
        trace = PipelineTrace(run_id=run_id, scenario=plan.scenario)
        t0 = time.perf_counter()

        result_data = await self._safe_call(stage_name, plan, coro, trace)

        total_ms = int((time.perf_counter() - t0) * 1000)
        trace.total_ms = total_ms

        agent_result = AgentResult(
            agent=agent_name,
            status="ok" if result_data is not None else "failed",
            confidence=0.8 if result_data is not None else 0.0,
            data={widget_key: result_data},
            latency_ms=total_ms,
        )
        return PipelineRun(
            run_id=run_id,
            scenario=plan.scenario,
            route=plan.route,
            agent_results={agent_name: agent_result},
            widget_payloads={widget_key: result_data},
            trace=trace,
        )

    async def _exec_sentiment(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
        **_kw,
    ) -> PipelineRun:
        return await self._exec_single_widget(
            plan,
            run_id=run_id,
            stage_name="sentiment_news.market_mood",
            agent_name="sentiment_news",
            coro=mcp.get_market_mood(asset_symbol),
            widget_key="MARKET_MOOD",
        )

    async def _exec_whale_tracker(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
        **_kw,
    ) -> PipelineRun:
        return await self._exec_single_widget(
            plan,
            run_id=run_id,
            stage_name="onchain_flow.whale_tracker",
            agent_name="onchain_flow",
            coro=mcp.get_whale_tracker(asset_symbol),
            widget_key="WHALE_TRACKER",
        )

    async def _exec_token_safety(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
        **_kw,
    ) -> PipelineRun:
        return await self._exec_single_widget(
            plan,
            run_id=run_id,
            stage_name="onchain_flow.token_onchain",
            agent_name="onchain_flow",
            coro=mcp.get_token_onchain(asset_symbol),
            widget_key="TOKEN_ONCHAIN",
        )

    async def _exec_narrative(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        run_id: str,
        **_kw,
    ) -> PipelineRun:
        return await self._exec_single_widget(
            plan,
            run_id=run_id,
            stage_name="sentiment_news.narrative_pulse",
            agent_name="sentiment_news",
            coro=mcp.get_narrative_pulse(),
            widget_key="NARRATIVE_PULSE",
        )

    async def _exec_portfolio(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        run_id: str,
        user_id: str = "",
        **_kw,
    ) -> PipelineRun:
        return await self._exec_single_widget(
            plan,
            run_id=run_id,
            stage_name="execution_decision.portfolio",
            agent_name="execution_decision",
            coro=mcp.get_portfolio_analysis(user_id),
            widget_key="PORTFOLIO_ANALYSIS",
        )

    async def _exec_btc_analysis(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
        **_kw,
    ) -> PipelineRun:
        return await self._exec_single_widget(
            plan,
            run_id=run_id,
            stage_name="composite.btc_analysis",
            agent_name="composite",
            coro=mcp.get_btc_analysis(asset_symbol),
            widget_key="BTC_ANALYSIS",
        )

    async def _exec_global_feed(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        run_id: str,
        **_kw,
    ) -> PipelineRun:
        return await self._exec_single_widget(
            plan,
            run_id=run_id,
            stage_name="sentiment_news.global_feed",
            agent_name="sentiment_news",
            coro=mcp.get_global_feed(),
            widget_key="GLOBAL_FEED",
        )

    async def _exec_daily_alpha(
        self,
        plan: PipelinePlan,
        *,
        mcp: Any,
        asset_symbol: str,
        run_id: str,
        **_kw,
    ) -> PipelineRun:
        trace = PipelineTrace(run_id=run_id, scenario="daily_alpha")
        t0 = time.perf_counter()

        results = await self._parallel_fetch(
            plan,
            trace,
            {
                "market_mood": mcp.get_market_mood(asset_symbol),
                "narrative_pulse": mcp.get_narrative_pulse(),
                "global_feed": mcp.get_global_feed(),
            },
        )

        total_ms = int((time.perf_counter() - t0) * 1000)
        trace.total_ms = total_ms

        agent_result = AgentResult(
            agent="sentiment_news",
            status="ok",
            confidence=0.82,
            data=results,
            latency_ms=total_ms,
        )
        return PipelineRun(
            run_id=run_id,
            scenario=plan.scenario,
            route=plan.route,
            agent_results={"sentiment_news": agent_result},
            widget_payloads={
                "MARKET_MOOD": results.get("market_mood"),
                "NARRATIVE_PULSE": results.get("narrative_pulse"),
                "GLOBAL_FEED": results.get("global_feed"),
            },
            trace=trace,
        )

    # -- Backward-compatible direct methods ----------------------------------

    async def execute_dashboard(
        self, plan: PipelinePlan, mcp: Any, asset_symbol: str, run_id: str
    ) -> PipelineRun:
        return await self.execute(plan, mcp=mcp, asset_symbol=asset_symbol, run_id=run_id)

    async def execute_quick_research(
        self, plan: PipelinePlan, mcp: Any, asset_symbol: str, run_id: str
    ) -> PipelineRun:
        return await self.execute(plan, mcp=mcp, asset_symbol=asset_symbol, run_id=run_id)

    async def execute_risk_overview(
        self, plan: PipelinePlan, mcp: Any, asset_symbol: str, user_id: str, run_id: str
    ) -> PipelineRun:
        return await self.execute(
            plan, mcp=mcp, asset_symbol=asset_symbol, user_id=user_id, run_id=run_id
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
        return await self.execute(
            plan,
            mcp=mcp,
            asset_symbol=asset_symbol,
            user_id=user_id,
            timeframes=timeframes,
            trade_agent=trade_agent,
            profile=profile,
            run_id=run_id,
        )

    # -- Helpers -------------------------------------------------------------

    async def _safe_call(
        self,
        stage_name: str,
        plan: PipelinePlan,
        coro,
        trace: PipelineTrace,
    ) -> Any:
        """Execute a coroutine with retry and tracing."""
        policy = plan.retry_policy
        last_error = None
        for attempt in range(1 + policy.max_retries):
            t = time.perf_counter()
            try:
                result = await coro
                ms = int((time.perf_counter() - t) * 1000)
                trace.add(StageTrace(stage=stage_name, status="ok", latency_ms=ms))
                return result
            except Exception as exc:
                ms = int((time.perf_counter() - t) * 1000)
                last_error = str(exc)
                logger.warning(
                    "Pipeline stage %s failed (attempt %d/%d): %s",
                    stage_name,
                    attempt + 1,
                    1 + policy.max_retries,
                    exc,
                )
                if attempt < policy.max_retries:
                    await asyncio.sleep(policy.backoff_seconds * (2**attempt))

        # All retries exhausted
        trace.add(
            StageTrace(
                stage=stage_name,
                status="failed",
                latency_ms=0,
                fallback_used=True,
                error=last_error,
            )
        )
        return None

    async def _parallel_fetch(
        self,
        plan: PipelinePlan,
        trace: PipelineTrace,
        tasks: dict[str, Any],
        *,
        agent_emit_fn: Any = None,
    ) -> dict[str, Any]:
        """Run multiple coroutines in parallel with per-task tracing.

        If ``agent_emit_fn`` is provided, it is called with agent IDs before
        parallel execution starts and with an empty list when all complete.
        This enables real-time agent visibility on the frontend.
        """
        keys = list(tasks.keys())
        coros = list(tasks.values())
        t0 = time.perf_counter()

        # Emit agent visibility before parallel execution
        if agent_emit_fn is not None:
            try:
                await agent_emit_fn(keys)
            except Exception:
                pass

        raw_results = await asyncio.gather(*coros, return_exceptions=True)

        # Clear agent visibility after parallel execution
        if agent_emit_fn is not None:
            try:
                await agent_emit_fn([])
            except Exception:
                pass

        results = {}
        for key, result in zip(keys, raw_results):
            ms = int((time.perf_counter() - t0) * 1000)
            if isinstance(result, Exception):
                logger.warning("Parallel stage %s failed: %s", key, result)
                trace.add(StageTrace(stage=key, status="failed", latency_ms=ms, error=str(result)))
                results[key] = None
            else:
                trace.add(StageTrace(stage=key, status="ok", latency_ms=ms))
                results[key] = result
        return results

    @staticmethod
    def _build_price_context(quick_stats: Any, asset: str) -> str:
        """Build price anchor string from quick_stats result."""
        if quick_stats is None:
            return ""
        if hasattr(quick_stats, "price") and quick_stats.price:
            return (
                f"Current {asset} price: ${quick_stats.price:,.2f}, "
                f"24h change: {quick_stats.change_24h_pct:+.1f}%, "
                f"market cap: ${quick_stats.market_cap:,.0f}. "
                f"Use this price as the anchor for all levels, flows, and analysis."
            )
        if isinstance(quick_stats, dict) and quick_stats.get("price"):
            return (
                f"Current {asset} price: ${quick_stats['price']:,.2f}. "
                f"Use this price as the anchor for all levels, flows, and analysis."
            )
        return ""

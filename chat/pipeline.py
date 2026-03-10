"""Unified chat pipeline entrypoints (router -> planner -> orchestrator).

Phase 2 enhancements:
  - Uses generic ``orchestrator.execute()`` with built-in retry/tracing
  - Logs ``PipelineTrace`` stages for observability
  - All scenarios share the same dispatch path
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from agents.contracts import PipelineRun
from agents.orchestrator import AgentOrchestrator
from agents.planner import PlanBuilder
from agents.router import IntentRouter
from logging_config import get_logger

logger = get_logger(__name__)


class ChatPipeline:
    """High-level orchestration facade for chat handlers."""

    def __init__(self) -> None:
        self.router = IntentRouter()
        self.planner = PlanBuilder()
        self.orchestrator = AgentOrchestrator()

    # -- Internal helpers ----------------------------------------------------

    def _new_run_id(self) -> str:
        return uuid.uuid4().hex[:12]

    def _log_stage(self, scenario: str, run_id: str, stage: str, latency_ms: int) -> None:
        logger.info(
            "Pipeline stage metric",
            extra={
                "event": "pipeline_stage_metric",
                "scenario": scenario,
                "pipeline_run_id": run_id,
                "stage": stage,
                "latency_ms": latency_ms,
            },
        )

    def _log_trace(self, run: PipelineRun) -> None:
        """Emit structured trace log for the full pipeline run."""
        if not run.trace:
            return
        for st in run.trace.stages:
            logger.info(
                "Pipeline trace stage",
                extra={
                    "event": "pipeline_trace",
                    "pipeline_run_id": run.run_id,
                    "scenario": run.scenario,
                    "stage": st.stage,
                    "status": st.status,
                    "latency_ms": st.latency_ms,
                    "fallback_used": st.fallback_used,
                    "error": st.error,
                },
            )
        logger.info(
            "Pipeline run complete",
            extra={
                "event": "pipeline_run_complete",
                "pipeline_run_id": run.run_id,
                "scenario": run.scenario,
                "total_ms": run.trace.total_ms,
                "stage_count": len(run.trace.stages),
            },
        )

    async def _run_scenario(
        self,
        query: str,
        scenario_override: str | None = None,
        *,
        mcp: Any,
        asset_symbol: str,
        user_id: str = "",
        timeframes: list[str] | None = None,
        trade_agent: Any = None,
        profile: Any = None,
    ) -> PipelineRun:
        """Unified pipeline: route -> plan -> execute -> trace."""
        # Phase 7: Assert asset_symbol is provided and non-empty
        if not asset_symbol or not asset_symbol.strip():
            logger.error(
                "Pipeline started without asset_symbol",
                extra={"event": "asset_assertion_failed", "query": query},
            )
        run_id = self._new_run_id()

        # Router
        t0 = time.perf_counter()
        decision = self.router.route(query)
        scenario = scenario_override or decision.scenario
        router_ms = int((time.perf_counter() - t0) * 1000)
        self._log_stage(scenario, run_id, "router", router_ms)

        # Planner
        t1 = time.perf_counter()
        plan = self.planner.build(scenario)
        planner_ms = int((time.perf_counter() - t1) * 1000)
        self._log_stage(scenario, run_id, "planner", planner_ms)

        # Orchestrator (generic dispatch)
        t2 = time.perf_counter()
        run = await self.orchestrator.execute(
            plan,
            mcp=mcp,
            asset_symbol=asset_symbol,
            run_id=run_id,
            user_id=user_id,
            timeframes=timeframes,
            trade_agent=trade_agent,
            profile=profile,
        )
        orchestrator_ms = int((time.perf_counter() - t2) * 1000)
        self._log_stage(scenario, run_id, "orchestrator", orchestrator_ms)

        run.stage_metrics_ms.update(
            {
                "router": router_ms,
                "planner": planner_ms,
                "orchestrator": orchestrator_ms,
            }
        )

        # Emit trace
        self._log_trace(run)

        return run

    # -- Public scenario methods (backward-compatible) -----------------------

    async def run_dashboard(self, *, mcp: Any, asset_symbol: str) -> PipelineRun:
        return await self._run_scenario("dashboard", mcp=mcp, asset_symbol=asset_symbol)

    async def run_quick_research(self, *, mcp: Any, asset_symbol: str) -> PipelineRun:
        return await self._run_scenario(
            "quick research",
            scenario_override="quick_research",
            mcp=mcp,
            asset_symbol=asset_symbol,
        )

    async def run_risk_overview(self, *, mcp: Any, asset_symbol: str, user_id: str) -> PipelineRun:
        return await self._run_scenario(
            "risk",
            scenario_override="risk_overview",
            mcp=mcp,
            asset_symbol=asset_symbol,
            user_id=user_id,
        )

    async def run_pre_trade(
        self,
        *,
        mcp: Any,
        asset_symbol: str,
        user_id: str,
        timeframes: list[str],
        trade_agent: Any,
        profile: Any,
    ) -> PipelineRun:
        return await self._run_scenario(
            "plan",
            scenario_override="pre_trade",
            mcp=mcp,
            asset_symbol=asset_symbol,
            user_id=user_id,
            timeframes=timeframes,
            trade_agent=trade_agent,
            profile=profile,
        )

    async def run_sentiment(self, *, mcp: Any, asset_symbol: str) -> PipelineRun:
        return await self._run_scenario(
            "sentiment",
            scenario_override="sentiment",
            mcp=mcp,
            asset_symbol=asset_symbol,
        )

    async def run_whale_tracker(self, *, mcp: Any, asset_symbol: str) -> PipelineRun:
        return await self._run_scenario(
            "whale tracker",
            scenario_override="whale_tracker",
            mcp=mcp,
            asset_symbol=asset_symbol,
        )

    async def run_token_safety(self, *, mcp: Any, asset_symbol: str) -> PipelineRun:
        return await self._run_scenario(
            "token safety",
            scenario_override="token_safety",
            mcp=mcp,
            asset_symbol=asset_symbol,
        )

    async def run_narrative(self, *, mcp: Any, asset_symbol: str) -> PipelineRun:
        return await self._run_scenario(
            "narrative",
            scenario_override="narrative",
            mcp=mcp,
            asset_symbol=asset_symbol,
        )

    async def run_daily_alpha(self, *, mcp: Any, asset_symbol: str) -> PipelineRun:
        return await self._run_scenario(
            "daily alpha",
            scenario_override="daily_alpha",
            mcp=mcp,
            asset_symbol=asset_symbol,
        )

    async def run_portfolio(self, *, mcp: Any, asset_symbol: str, user_id: str) -> PipelineRun:
        return await self._run_scenario(
            "portfolio",
            scenario_override="portfolio",
            mcp=mcp,
            asset_symbol=asset_symbol,
            user_id=user_id,
        )

    async def run_btc_analysis(self, *, mcp: Any, asset_symbol: str) -> PipelineRun:
        return await self._run_scenario(
            "analyze",
            scenario_override="btc_analysis",
            mcp=mcp,
            asset_symbol=asset_symbol,
        )

    async def run_global_feed(self, *, mcp: Any, asset_symbol: str) -> PipelineRun:
        return await self._run_scenario(
            "global feed",
            scenario_override="global_feed",
            mcp=mcp,
            asset_symbol=asset_symbol,
        )

"""Unified chat pipeline entrypoints (router -> planner -> orchestrator)."""

from __future__ import annotations

import time
import uuid
from typing import Any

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

    def _log_stage_metric(self, scenario: str, run_id: str, stage: str, latency_ms: int) -> None:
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

    async def run_dashboard(self, *, mcp: Any, asset_symbol: str):
        run_id = uuid.uuid4().hex[:12]
        t0 = time.perf_counter()
        decision = self.router.route("dashboard")
        router_ms = int((time.perf_counter() - t0) * 1000)
        self._log_stage_metric("dashboard", run_id, "router", router_ms)

        t1 = time.perf_counter()
        plan = self.planner.build(decision.scenario)
        planner_ms = int((time.perf_counter() - t1) * 1000)
        self._log_stage_metric("dashboard", run_id, "planner", planner_ms)

        t2 = time.perf_counter()
        run = await self.orchestrator.execute_dashboard(plan, mcp, asset_symbol, run_id)
        orchestrator_ms = int((time.perf_counter() - t2) * 1000)
        self._log_stage_metric("dashboard", run_id, "orchestrator", orchestrator_ms)
        run.stage_metrics_ms.update(
            {"router": router_ms, "planner": planner_ms, "orchestrator": orchestrator_ms}
        )
        return run

    async def run_quick_research(self, *, mcp: Any, asset_symbol: str):
        run_id = uuid.uuid4().hex[:12]
        t0 = time.perf_counter()
        _decision = self.router.route("quick research")
        router_ms = int((time.perf_counter() - t0) * 1000)
        self._log_stage_metric("quick_research", run_id, "router", router_ms)

        t1 = time.perf_counter()
        plan = self.planner.build("quick_research")
        planner_ms = int((time.perf_counter() - t1) * 1000)
        self._log_stage_metric("quick_research", run_id, "planner", planner_ms)

        t2 = time.perf_counter()
        run = await self.orchestrator.execute_quick_research(plan, mcp, asset_symbol, run_id)
        orchestrator_ms = int((time.perf_counter() - t2) * 1000)
        self._log_stage_metric("quick_research", run_id, "orchestrator", orchestrator_ms)
        run.stage_metrics_ms.update(
            {"router": router_ms, "planner": planner_ms, "orchestrator": orchestrator_ms}
        )
        return run

    async def run_risk_overview(self, *, mcp: Any, asset_symbol: str, user_id: str):
        run_id = uuid.uuid4().hex[:12]
        t0 = time.perf_counter()
        _decision = self.router.route("risk")
        router_ms = int((time.perf_counter() - t0) * 1000)
        self._log_stage_metric("risk_overview", run_id, "router", router_ms)

        t1 = time.perf_counter()
        plan = self.planner.build("risk_overview")
        planner_ms = int((time.perf_counter() - t1) * 1000)
        self._log_stage_metric("risk_overview", run_id, "planner", planner_ms)

        t2 = time.perf_counter()
        run = await self.orchestrator.execute_risk_overview(
            plan, mcp, asset_symbol, user_id, run_id,
        )
        orchestrator_ms = int((time.perf_counter() - t2) * 1000)
        self._log_stage_metric("risk_overview", run_id, "orchestrator", orchestrator_ms)
        run.stage_metrics_ms.update(
            {"router": router_ms, "planner": planner_ms, "orchestrator": orchestrator_ms}
        )
        return run

    async def run_pre_trade(
        self,
        *,
        mcp: Any,
        asset_symbol: str,
        user_id: str,
        timeframes: list[str],
        trade_agent: Any,
        profile: Any,
    ):
        run_id = uuid.uuid4().hex[:12]
        t0 = time.perf_counter()
        _decision = self.router.route("plan")
        router_ms = int((time.perf_counter() - t0) * 1000)
        self._log_stage_metric("pre_trade", run_id, "router", router_ms)

        t1 = time.perf_counter()
        plan = self.planner.build("pre_trade")
        planner_ms = int((time.perf_counter() - t1) * 1000)
        self._log_stage_metric("pre_trade", run_id, "planner", planner_ms)

        t2 = time.perf_counter()
        run = await self.orchestrator.execute_pre_trade(
            plan,
            mcp=mcp,
            asset_symbol=asset_symbol,
            user_id=user_id,
            timeframes=timeframes,
            trade_agent=trade_agent,
            profile=profile,
            run_id=run_id,
        )
        orchestrator_ms = int((time.perf_counter() - t2) * 1000)
        self._log_stage_metric("pre_trade", run_id, "orchestrator", orchestrator_ms)
        run.stage_metrics_ms.update(
            {"router": router_ms, "planner": planner_ms, "orchestrator": orchestrator_ms}
        )
        return run

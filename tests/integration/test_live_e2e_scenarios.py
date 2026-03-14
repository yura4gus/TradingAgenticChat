"""Live E2E scenario smoke for pipeline (optional).

Run only when explicitly enabled on Python 3.11+:
  RUN_LIVE_MODEL_SMOKE=1 ANTHROPIC_API_KEY=... python3 -m pytest \
    --no-cov -m live_model tests/test_live_e2e_scenarios.py
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

import pytest

if sys.version_info < (3, 11):
    pytest.skip("Live E2E requires Python 3.11+", allow_module_level=True)

from agents.day_trader_agent import DayTraderAgent
from chat.pipeline import ChatPipeline
from llm.factory import create_llm_provider
from mcp_bus.orchestrator import MCPOrchestrator
from models.user_profile import (
    AnalysisConfig,
    RiskConfig,
    RiskProfile,
    TradingStyle,
    UserGoal,
    UserProfile,
    WidgetConfig,
)

pytestmark = pytest.mark.live_model


def _p95(values: list[int]) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    idx = int(round(0.95 * (len(ordered) - 1)))
    return ordered[idx]


def _widget_completeness(widget_payloads: dict) -> dict[str, float]:
    result: dict[str, float] = {}
    for key, payload in widget_payloads.items():
        if hasattr(payload, "model_dump"):
            data = payload.model_dump()
        elif hasattr(payload, "__dict__"):
            data = vars(payload)
        elif isinstance(payload, dict):
            data = payload
        else:
            result[key] = 1.0
            continue

        if not isinstance(data, dict) or not data:
            result[key] = 0.0
            continue
        total = 0
        filled = 0
        for v in data.values():
            total += 1
            if v is None:
                continue
            if isinstance(v, str) and not v.strip():
                continue
            if isinstance(v, (list, dict)) and len(v) == 0:
                continue
            filled += 1
        result[key] = round(filled / max(1, total), 3)
    return result


def _write_markdown_summary(report_json: dict) -> None:
    path = Path("reports/live_e2e_report.md")
    lines = ["# Live E2E Report", ""]

    pre_trade = report_json.get("pre_trade")
    if isinstance(pre_trade, dict):
        lat = pre_trade.get("latency_ms", {})
        lines.extend(
            [
                "## Pre-trade",
                f"- Runs: {pre_trade.get('runs', 0)}",
                f"- Median total latency: {lat.get('median', 0)} ms",
                f"- P95 total latency: {lat.get('p95', 0)} ms",
                f"- Pipeline run id: {pre_trade.get('pipeline_run_id', '--')}",
                "- Widget completeness:",
            ]
        )
        for k, v in (pre_trade.get("widget_completeness", {}) or {}).items():
            lines.append(f"  - {k}: {v}")
        lines.append("")

    dashboard = report_json.get("dashboard")
    if isinstance(dashboard, dict):
        lines.extend(
            [
                "## Dashboard",
                f"- Pipeline run id: {dashboard.get('pipeline_run_id', '--')}",
                "- Stage metrics (ms):",
            ]
        )
        for k, v in (dashboard.get("stage_metrics_ms", {}) or {}).items():
            lines.append(f"  - {k}: {v}")
        lines.append("- Widget completeness:")
        for k, v in (dashboard.get("widget_completeness", {}) or {}).items():
            lines.append(f"  - {k}: {v}")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _profile() -> UserProfile:
    return UserProfile(
        user_id="live-smoke",
        style=TradingStyle.DAY,
        risk_profile=RiskProfile.BALANCED,
        goals=[UserGoal.OPPORTUNITIES],
        risk_config=RiskConfig(
            risk_per_trade_pct=1.0,
            max_drawdown_pct=6.0,
            max_daily_trades=6,
            stop_loss_type="atr",
            trailing_stop=True,
            max_position_size_pct=12.0,
        ),
        analysis_config=AnalysisConfig(
            default_timeframes=["1h", "4h"],
            analysis_depth="standard",
            signal_strictness="standard",
            data_priority=["technical", "onchain", "news"],
        ),
        widget_config=WidgetConfig(),
    )


@pytest.mark.asyncio
async def test_live_e2e_pre_trade_pipeline():
    if sys.version_info < (3, 11):
        pytest.skip("live e2e smoke requires Python 3.11+")
    if os.environ.get("RUN_LIVE_MODEL_SMOKE") != "1":
        pytest.skip("Set RUN_LIVE_MODEL_SMOKE=1 to run live e2e smoke")

    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        pytest.skip("ANTHROPIC_API_KEY not set")

    llm = create_llm_provider(
        provider_name="claude",
        anthropic_api_key=key,
        claude_model=os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-20250514"),
    )

    profile = _profile()
    trade_agent = DayTraderAgent(llm=llm)
    pipeline = ChatPipeline()
    mcp = MCPOrchestrator()

    runs = max(1, int(os.environ.get("LIVE_E2E_RUNS", "1")))
    total_latencies: list[int] = []
    latest_completeness: dict[str, float] = {}

    for _ in range(runs):
        run = await pipeline.run_pre_trade(
            mcp=mcp,
            asset_symbol="ETH",
            user_id=profile.user_id,
            timeframes=profile.analysis_config.default_timeframes,
            trade_agent=trade_agent,
            profile=profile,
        )

        assert "SNAPSHOT" in run.widget_payloads
        assert "SETUP" in run.widget_payloads
        assert "CONFIRM" in run.widget_payloads
        assert {"router", "planner", "orchestrator"}.issubset(run.stage_metrics_ms.keys())
        total_latencies.append(sum(run.stage_metrics_ms.values()))
        latest_completeness = _widget_completeness(run.widget_payloads)

    print(
        f"pre_trade total latency ms: median={int(median(total_latencies))}"
        f" p95={_p95(total_latencies)} runs={runs}"
    )

    report_path = Path("reports/live_e2e_report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "pre_trade": {
            "runs": runs,
            "latency_ms": {
                "median": int(median(total_latencies)),
                "p95": _p95(total_latencies),
            },
            "pipeline_run_id": run.run_id,
            "widget_completeness": latest_completeness,
        },
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    _write_markdown_summary(report)


@pytest.mark.asyncio
async def test_live_e2e_dashboard_pipeline():
    if sys.version_info < (3, 11):
        pytest.skip("live e2e smoke requires Python 3.11+")
    if os.environ.get("RUN_LIVE_MODEL_SMOKE") != "1":
        pytest.skip("Set RUN_LIVE_MODEL_SMOKE=1 to run live e2e smoke")

    pipeline = ChatPipeline()
    mcp = MCPOrchestrator()
    run = await pipeline.run_dashboard(mcp=mcp, asset_symbol="ETH")

    assert {
        "QUICK_STATS",
        "MARKET_MOOD",
        "FLOW_PRESSURE",
        "LEVELS",
        "INDICATORS",
        "WHALE_TRACKER",
    }.issubset(run.widget_payloads.keys())
    assert {"router", "planner", "orchestrator"}.issubset(run.stage_metrics_ms.keys())

    report_path = Path("reports/live_e2e_report.json")
    existing = {}
    if report_path.exists():
        try:
            existing = json.loads(report_path.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    existing["dashboard"] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "pipeline_run_id": run.run_id,
        "stage_metrics_ms": run.stage_metrics_ms,
        "widget_completeness": _widget_completeness(run.widget_payloads),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    _write_markdown_summary(existing)

"""Planner builds execution DAG for scenarios."""

from __future__ import annotations

from agents.contracts import PipelinePlan, WidgetJob


class PlanBuilder:
    """Build scenario-specific orchestration plans."""

    def build(self, scenario: str) -> PipelinePlan:
        if scenario == "dashboard":
            jobs = [
                WidgetJob(
                    "QUICK_STATS",
                    "widget.quick_stats.v1",
                    "onchain_flow",
                    "Preparing quick stats",
                ),
                WidgetJob(
                    "MARKET_MOOD",
                    "widget.market_mood.v1",
                    "sentiment_news",
                    "Preparing market mood",
                ),
                WidgetJob(
                    "FLOW_PRESSURE",
                    "widget.flow_pressure.v1",
                    "onchain_flow",
                    "Building flow pressure",
                ),
                WidgetJob("LEVELS", "widget.levels.v1", "technical", "Building levels"),
                WidgetJob("INDICATORS", "widget.indicators.v1", "technical", "Building indicators"),
                WidgetJob(
                    "WHALE_TRACKER",
                    "widget.whale_tracker.v1",
                    "onchain_flow",
                    "Building whale tracker",
                ),
            ]
            return PipelinePlan(
                scenario="dashboard",
                route="dashboard",
                parallel_agents=["technical", "onchain_flow", "sentiment_news"],
                sequential_agents=["widget_assembler"],
                widget_jobs=jobs,
            )

        if scenario == "quick_research":
            jobs = [
                WidgetJob(
                    "MARKET_MOOD",
                    "widget.market_mood.v1",
                    "sentiment_news",
                    "Building market mood",
                ),
                WidgetJob(
                    "NARRATIVE_PULSE",
                    "widget.narrative_pulse.v1",
                    "sentiment_news",
                    "Building narrative pulse",
                ),
            ]
            return PipelinePlan(
                scenario="quick_research",
                route="quick_research",
                parallel_agents=["sentiment_news"],
                sequential_agents=["widget_assembler"],
                widget_jobs=jobs,
            )

        if scenario == "risk_overview":
            jobs = [
                WidgetJob(
                    "PORTFOLIO_ANALYSIS",
                    "widget.portfolio_analysis.v1",
                    "execution_decision",
                    "Building portfolio analysis",
                ),
                WidgetJob(
                    "RISK_WARNING",
                    "widget.risk_warning.v1",
                    "execution_decision",
                    "Building risk warnings",
                ),
            ]
            return PipelinePlan(
                scenario="risk_overview",
                route="risk_overview",
                parallel_agents=["execution_decision"],
                sequential_agents=["widget_assembler"],
                widget_jobs=jobs,
            )

        if scenario == "pre_trade":
            jobs = [
                WidgetJob(
                    "SNAPSHOT",
                    "widget.snapshot.v1",
                    "coordinator",
                    "Building context snapshot",
                ),
                WidgetJob(
                    "SETUP",
                    "widget.setup_confirm.v1",
                    "execution_decision",
                    "Building setup card",
                ),
                WidgetJob(
                    "CONFIRM",
                    "widget.setup_confirm.v1",
                    "execution_decision",
                    "Building confirmation card",
                ),
            ]
            return PipelinePlan(
                scenario="pre_trade",
                route="pre_trade",
                parallel_agents=["technical", "onchain_flow", "sentiment_news"],
                sequential_agents=["execution_decision", "widget_assembler"],
                widget_jobs=jobs,
            )

        # -- Single-widget scenarios -----------------------------------------------

        if scenario == "sentiment":
            return PipelinePlan(
                scenario="sentiment",
                route="sentiment",
                parallel_agents=["sentiment_news"],
                sequential_agents=[],
                widget_jobs=[
                    WidgetJob(
                        "MARKET_MOOD",
                        "widget.market_mood.v1",
                        "sentiment_news",
                        "Building market mood",
                    ),
                ],
            )

        if scenario == "whale_tracker":
            return PipelinePlan(
                scenario="whale_tracker",
                route="whale_tracker",
                parallel_agents=["onchain_flow"],
                sequential_agents=[],
                widget_jobs=[
                    WidgetJob(
                        "WHALE_TRACKER",
                        "widget.whale_tracker.v1",
                        "onchain_flow",
                        "Building whale tracker",
                    ),
                ],
            )

        if scenario == "token_safety":
            return PipelinePlan(
                scenario="token_safety",
                route="token_safety",
                parallel_agents=["onchain_flow"],
                sequential_agents=[],
                widget_jobs=[
                    WidgetJob(
                        "TOKEN_ONCHAIN",
                        "widget.token_onchain.v1",
                        "onchain_flow",
                        "Building token on-chain analysis",
                    ),
                ],
            )

        if scenario == "narrative":
            return PipelinePlan(
                scenario="narrative",
                route="narrative",
                parallel_agents=["sentiment_news"],
                sequential_agents=[],
                widget_jobs=[
                    WidgetJob(
                        "NARRATIVE_PULSE",
                        "widget.narrative_pulse.v1",
                        "sentiment_news",
                        "Building narrative pulse",
                    ),
                ],
            )

        if scenario == "daily_alpha":
            return PipelinePlan(
                scenario="daily_alpha",
                route="daily_alpha",
                parallel_agents=["sentiment_news", "onchain_flow", "technical"],
                sequential_agents=[],
                widget_jobs=[
                    WidgetJob(
                        "MARKET_MOOD",
                        "widget.market_mood.v1",
                        "sentiment_news",
                        "Building market mood",
                    ),
                    WidgetJob(
                        "NARRATIVE_PULSE",
                        "widget.narrative_pulse.v1",
                        "sentiment_news",
                        "Building narrative pulse",
                    ),
                    WidgetJob(
                        "GLOBAL_FEED",
                        "widget.global_feed.v1",
                        "sentiment_news",
                        "Building global feed",
                    ),
                ],
            )

        if scenario == "portfolio":
            return PipelinePlan(
                scenario="portfolio",
                route="portfolio",
                parallel_agents=["execution_decision"],
                sequential_agents=[],
                widget_jobs=[
                    WidgetJob(
                        "PORTFOLIO_ANALYSIS",
                        "widget.portfolio_analysis.v1",
                        "execution_decision",
                        "Building portfolio analysis",
                    ),
                ],
            )

        if scenario == "btc_analysis":
            return PipelinePlan(
                scenario="btc_analysis",
                route="btc_analysis",
                parallel_agents=["technical", "onchain_flow", "sentiment_news"],
                sequential_agents=[],
                widget_jobs=[
                    WidgetJob(
                        "BTC_ANALYSIS",
                        "widget.btc_analysis.v1",
                        "composite",
                        "Building BTC analysis",
                    ),
                ],
            )

        if scenario == "global_feed":
            return PipelinePlan(
                scenario="global_feed",
                route="global_feed",
                parallel_agents=["sentiment_news"],
                sequential_agents=[],
                widget_jobs=[
                    WidgetJob(
                        "GLOBAL_FEED",
                        "widget.global_feed.v1",
                        "sentiment_news",
                        "Building global feed",
                    ),
                ],
            )

        return PipelinePlan(
            scenario=scenario,
            route=scenario,
            parallel_agents=[],
            sequential_agents=[],
            widget_jobs=[],
        )

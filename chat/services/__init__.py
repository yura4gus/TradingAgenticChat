"""Business-logic services extracted from chat/handlers/domain.py.

Each service groups related handlers by domain:
  - market_service    — sentiment, whale_tracker, token_safety, narrative, btc_analysis
  - dashboard_service — dashboard
  - analysis_service  — analyze, asset_snapshot, quick_research, compare
  - trade_service     — trade_plan, pre_trade, daily_alpha, trade_ideas, confirm/cancel
  - portfolio_service — portfolio_analysis, rebalance, risk_warning, risk_overview
  - orders_service    — orders_status, decision_trace, position_management, level_monitoring
  - summary_service   — natural_language, profiling, status, global_feed, model_info
"""

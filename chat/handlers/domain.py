"""Domain handlers — TEMPLATE_HANDLERS registry.

All handle_* functions have been extracted to ``chat/services/`` in Phase 3.
This module re-exports them and wires the TEMPLATE_HANDLERS mapping.
"""

from __future__ import annotations

from chat.services.analysis_service import (  # noqa: F401
    handle_analyze,
    handle_asset_snapshot,
    handle_compare,
    handle_quick_research,
)
from chat.services.dashboard_service import handle_dashboard  # noqa: F401
from chat.services.market_service import (  # noqa: F401
    handle_btc_analysis,
    handle_narrative,
    handle_sentiment,
    handle_token_safety,
    handle_whale_tracker,
)
from chat.services.orders_service import (  # noqa: F401
    handle_decision_audit_template,
    handle_decision_trace,
    handle_level_monitoring,
    handle_orders_status,
    handle_orders_status_template,
    handle_position_management,
)
from chat.services.portfolio_service import (  # noqa: F401
    handle_portfolio_analysis,
    handle_rebalance,
    handle_risk_overview,
    handle_risk_warning,
)
from chat.services.summary_service import (  # noqa: F401
    handle_global_feed,
    handle_model_info,
    handle_natural_language,
    handle_profile_recast,
    handle_profiling,
    handle_status,
)
from chat.services.trade_service import (  # noqa: F401
    handle_analysis_only,
    handle_cancel_orders_template,
    handle_confirm_execute_template,
    handle_daily_alpha,
    handle_pre_trade,
    handle_trade_ideas,
    handle_trade_plan,
)

# Template name -> handler mapping (all 25 user-triggerable templates)
TEMPLATE_HANDLERS = {
    # Original 10
    "sentiment": handle_sentiment,
    "whale_tracker": handle_whale_tracker,
    "token_safety": handle_token_safety,
    "daily_alpha": handle_daily_alpha,
    "narrative": handle_narrative,
    "portfolio_analysis": handle_portfolio_analysis,
    "rebalance": handle_rebalance,
    "btc_analysis": handle_btc_analysis,
    "trade_ideas": handle_trade_ideas,
    "compare": handle_compare,
    # Newly wired 15
    "profiling": handle_profiling,
    "asset_snapshot": handle_asset_snapshot,
    "quick_research": handle_quick_research,
    "risk_overview": handle_risk_overview,
    "orders_status": handle_orders_status_template,
    "pre_trade": handle_pre_trade,
    "confirm_execute": handle_confirm_execute_template,
    "cancel_orders": handle_cancel_orders_template,
    "position_management": handle_position_management,
    "level_monitoring": handle_level_monitoring,
    "decision_audit": handle_decision_audit_template,
    "profile_recast": handle_profile_recast,
    "analysis_only": handle_analysis_only,
}

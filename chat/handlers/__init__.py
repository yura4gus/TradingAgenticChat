"""chat.handlers package — backward-compatible re-exports.

Phase 3: The monolithic ``chat/handlers.py`` has been split into:
  - ``constants.py``      — STAGE_LABELS, _EXPANDED_KINDS, _PROCESS_STANDARD
  - ``state_emitters.py`` — send_widget, send_request_state, send_process_state, etc.
  - ``hydration.py``      — send_coin_state_replay, send_full_hydration
  - ``domain.py``         — TEMPLATE_HANDLERS registry (re-exports from chat/services/)

Phase 3b: All handle_* functions extracted to ``chat/services/``:
  - market_service, dashboard_service, analysis_service, trade_service,
    portfolio_service, orders_service, summary_service

Phase 6: Added ``RequestLifecycle`` state machine and ``WidgetOutput`` contract.

All existing ``from chat.handlers import X`` imports continue to work.
"""

# --- Constants ---
from chat.handlers.constants import (  # noqa: F401
    STAGE_LABELS,
    _EXPANDED_KINDS,
    _PROCESS_STANDARD,
)

# --- State emitters & infrastructure ---
from chat.handlers.state_emitters import (  # noqa: F401
    WidgetBatch,
    _buffer_state_event,
    _guard_request_asset,
    _request_meta,
    _widget_completeness,
    _widget_sources,
    check_credits,
    send_asset_state,
    send_chat_state,
    send_credits_state,
    send_flow_state,
    send_llm_state,
    send_pipeline_summary,
    send_process_state,
    send_profile_state,
    send_request_state,
    send_setup_state,
    send_widget,
)

# --- Hydration ---
from chat.handlers.hydration import (  # noqa: F401
    chat_pipeline,
    send_coin_state_replay,
    send_full_hydration,
)

# --- Domain handlers ---
from chat.handlers.domain import (  # noqa: F401
    TEMPLATE_HANDLERS,
    handle_analysis_only,
    handle_analyze,
    handle_asset_snapshot,
    handle_btc_analysis,
    handle_cancel_orders_template,
    handle_compare,
    handle_confirm_execute_template,
    handle_daily_alpha,
    handle_dashboard,
    handle_decision_audit_template,
    handle_decision_trace,
    handle_global_feed,
    handle_level_monitoring,
    handle_model_info,
    handle_narrative,
    handle_natural_language,
    handle_orders_status,
    handle_orders_status_template,
    handle_portfolio_analysis,
    handle_position_management,
    handle_pre_trade,
    handle_profile_recast,
    handle_profiling,
    handle_quick_research,
    handle_rebalance,
    handle_risk_overview,
    handle_risk_warning,
    handle_sentiment,
    handle_status,
    handle_token_safety,
    handle_trade_ideas,
    handle_trade_plan,
    handle_whale_tracker,
)

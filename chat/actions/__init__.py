"""chat.actions package — backward-compatible re-exports.

Phase 5: The monolithic ``chat/actions.py`` has been split into:
  - ``helpers.py``           — _action_request_meta, _log_action_intent
  - ``navigation.py``        — on_set_asset_context, on_hot_command, on_show_dashboard
  - ``quick_actions.py``     — qa_* callbacks
  - ``setup_actions.py``     — confirm_execute, cancel_plan, close_setup, generate/apply
  - ``position_actions.py``  — check_position, move_stop, partial_close, cancel_position
  - ``trace_actions.py``     — show_trace, show_risk_warning, dismiss
  - ``template_executor.py`` — _execute_template, execute_template

All existing ``from chat.actions import X`` imports continue to work.
"""

# --- Helpers ---
from chat.actions.helpers import (  # noqa: F401
    _action_request_meta,
    _log_action_intent,
)

# --- Navigation ---
from chat.actions.navigation import (  # noqa: F401
    on_hot_command,
    on_set_asset_context,
    on_show_dashboard,
)

# --- Quick actions ---
from chat.actions.quick_actions import (  # noqa: F401
    on_qa_btc_analysis,
    on_qa_compare,
    on_qa_daily_alpha,
    on_qa_sentiment,
    on_qa_trade_ideas,
    on_qa_whale_tracker,
    on_quick_action,
)

# --- Setup actions ---
from chat.actions.setup_actions import (  # noqa: F401
    on_apply_setup,
    on_cancel_plan,
    on_close_setup,
    on_confirm_execute,
    on_generate_setup,
)

# --- Position actions ---
from chat.actions.position_actions import (  # noqa: F401
    on_cancel_position,
    on_check_position,
    on_move_stop_breakeven,
    on_partial_close,
)

# --- Trace actions ---
from chat.actions.trace_actions import (  # noqa: F401
    on_dismiss,
    on_show_risk_warning,
    on_show_trace,
)

# --- Template executor ---
from chat.actions.template_executor import (  # noqa: F401
    execute_template,
)

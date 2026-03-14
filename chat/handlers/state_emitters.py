"""State emitters — backward-compatible re-export shim.

Phase 2: Split into focused modules:
  - ``emitter_common.py``   — shared helpers (_buffer_state_event, _guard_request_asset, _request_meta)
  - ``widget_emitter.py``   — send_widget, WidgetBatch, _widget_sources, _widget_completeness
  - ``request_emitter.py``  — send_request_state, send_process_state, emit_process_step_event, etc.
  - ``flow_emitter.py``     — send_flow_state, send_pipeline_summary
  - ``billing_emitter.py``  — send_credits_state, send_asset_state, send_setup_state, etc.

All existing ``from chat.handlers.state_emitters import X`` imports continue to work.
"""

# --- Re-exports from backward-compatible modules kept for historical import paths ---

from chat.billing import run_billed  # noqa: F401 — re-exported for backward compat
from chat.handlers.constants import (  # noqa: F401 — re-exported
    STAGE_LABELS,
    _EXPANDED_KINDS,
    _PROCESS_STANDARD,
)
from chat.handlers.emitter_common import (  # noqa: F401
    _REQUEST_ASSET_MAP_MAX,
    _buffer_state_event,
    _guard_request_asset,
    _request_meta,
)
from chat.handlers.widget_emitter import (  # noqa: F401
    WidgetBatch,
    _widget_completeness,
    _widget_sources,
    send_widget,
)
from chat.handlers.request_emitter import (  # noqa: F401
    complete_request_lifecycle,
    emit_process_step_event,
    emit_request_record,
    send_process_state,
    send_request_state,
)
from chat.handlers.flow_emitter import (  # noqa: F401
    send_flow_state,
    send_pipeline_summary,
)
from chat.handlers.billing_emitter import (  # noqa: F401
    check_credits,
    send_asset_state,
    send_chat_state,
    send_credits_state,
    send_llm_state,
    send_profile_state,
    send_setup_state,
)
from chat.request_lifecycle import RequestLifecycle, LifecycleStatus, TERMINAL_STATUSES  # noqa: F401
from chat.widget_contracts import validate_widget_payload  # noqa: F401
from runtime.session.adapter import session  # noqa: F401 — re-exported for backward compat
from runtime.session.state import KNOWN_ASSETS  # noqa: F401

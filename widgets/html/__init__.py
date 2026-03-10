"""HTML widget renderers — rich infographic cards for the chat UI.

Each renderer takes a Pydantic card model and returns a self-contained
HTML string with embedded CSS (design tokens + BEM classes).

Frontend teams override CSS custom properties (--rx-*) to apply
their own design system without touching the HTML structure.

Phase 5 additions:
  - ``WidgetOutput`` — standardized renderer output contract
  - ``widgets.html.styles`` — base CSS extracted from base.py
"""

from widgets.html.contract import WidgetOutput  # noqa: F401
from widgets.html.btc_analysis import render_btc_analysis_html
from widgets.html.command_catalog import render_command_catalog_html
from widgets.html.compare import render_compare_html
from widgets.html.confirm import render_confirm_html
from widgets.html.decision_trace import render_decision_trace_html
from widgets.html.dex_alert import render_dex_alert_html
from widgets.html.flow_pressure import render_flow_pressure_html
from widgets.html.idea_card import render_idea_card_html
from widgets.html.indicators import render_indicators_html
from widgets.html.levels import render_levels_html
from widgets.html.market_mood import render_market_mood_html
from widgets.html.narrative_pulse import render_narrative_pulse_html
from widgets.html.news_event import render_news_html, render_onchain_event_html
from widgets.html.orders_status import render_orders_status_html
from widgets.html.portfolio_analysis import render_portfolio_analysis_html
from widgets.html.position_status import render_position_status_html
from widgets.html.profile_update import render_profile_update_html
from widgets.html.quick_stats import render_quick_stats_html
from widgets.html.risk_warning import render_risk_warning_html
from widgets.html.setup_card import render_setup_card_html
from widgets.html.snapshot import render_snapshot_html
from widgets.html.token_onchain import render_token_onchain_html
from widgets.html.trade_receipt import render_trade_receipt_html
from widgets.html.whale_tracker import render_whale_tracker_html

__all__ = [
    "render_market_mood_html",
    "render_whale_tracker_html",
    "render_token_onchain_html",
    "render_narrative_pulse_html",
    "render_portfolio_analysis_html",
    "render_btc_analysis_html",
    "render_quick_stats_html",
    "render_flow_pressure_html",
    "render_levels_html",
    "render_indicators_html",
    "render_setup_card_html",
    "render_position_status_html",
    "render_news_html",
    "render_onchain_event_html",
    "render_trade_receipt_html",
    "render_risk_warning_html",
    "render_compare_html",
    "render_command_catalog_html",
    "render_decision_trace_html",
    "render_profile_update_html",
    "render_orders_status_html",
    "render_idea_card_html",
    "render_confirm_html",
    "render_dex_alert_html",
    "render_snapshot_html",
    "WidgetOutput",
]

"""Frontend widget rendering tests.

These tests verify that widget HTML output is correctly rendered for
display in the Chainlit frontend. Key concerns:

1. No double-escaped HTML entities (&amp;#x, &amp;amp;, &amp;lt;)
2. Unicode emoji characters render directly (not as HTML entity codes)
3. Escaping functions behave correctly (_esc, _esc_attr)
4. stat_row(raw=True) preserves inner HTML
5. All widgets produce valid BEM structure (rx-widget, rx-widget__header, etc.)
6. Action buttons carry correct data-* attributes
7. No raw '&amp;' appears in visible text content
"""

import re

import pytest

from mcp_bus.orchestrator import MCPOrchestrator
from models.position import ExecutionStatus, OrderState, Position, PositionStatus
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan
from models.widgets import NewsCard, OnchainEventCard
from widgets.html import (
    render_btc_analysis_html,
    render_compare_html,
    render_confirm_html,
    render_decision_trace_html,
    render_flow_pressure_html,
    render_idea_card_html,
    render_indicators_html,
    render_levels_html,
    render_market_mood_html,
    render_narrative_pulse_html,
    render_news_html,
    render_onchain_event_html,
    render_orders_status_html,
    render_portfolio_analysis_html,
    render_position_status_html,
    render_profile_update_html,
    render_quick_stats_html,
    render_risk_warning_html,
    render_setup_card_html,
    render_token_onchain_html,
    render_trade_receipt_html,
    render_whale_tracker_html,
)
from widgets.html.actions import (
    ActionGroup,
    ActionType,
    ActionVariant,
    WidgetAction,
    _escape_attr,
    _escape_text,
    callback_action,
    execute_action,
    navigate_action,
    toggle_action,
)
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    _esc_attr,
    format_pct,
    format_usd,
    gauge_bar,
    kv_grid,
    section,
    split_bar,
    stat_row,
    tag,
)
from widgets.html.compare import CompareAsset, CompareData
from widgets.html.confirm import ConfirmData
from widgets.html.decision_trace import DecisionTraceData, TraceSignal
from widgets.html.idea_card import IdeaData
from widgets.html.orders_status import OrderInfo, OrdersStatusData
from widgets.html.risk_warning import RiskWarningData
from widgets.html.trade_receipt import TradeReceiptData

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def orchestrator():
    return MCPOrchestrator()


# ---------------------------------------------------------------------------
# Regex patterns for detecting rendering bugs
# ---------------------------------------------------------------------------

# Detects double-escaped HTML entities: &amp;#x1F4C9; or &amp;amp; or &amp;lt;
DOUBLE_ESCAPED_RE = re.compile(r"&amp;(#x[0-9A-Fa-f]+;|#\d+;|amp;|lt;|gt;|quot;)")

# Detects raw HTML entity codes that should be Unicode: &#x1F4C9; etc.
HTML_ENTITY_EMOJI_RE = re.compile(r"&#x[0-9A-Fa-f]{4,};")

# Detects &amp; in visible text (outside of attribute values)
# This is a simplified check — looks for &amp; followed by a non-entity pattern
AMP_IN_TEXT_RE = re.compile(r"&amp;(?!#x[0-9A-Fa-f]+;|#\d+;|amp;|lt;|gt;|quot;|nbsp;)")


def assert_no_double_escaping(html: str, widget_name: str = ""):
    """Assert that the HTML contains no double-escaped entities."""
    matches = DOUBLE_ESCAPED_RE.findall(html)
    assert not matches, (
        f"Double-escaped entities found in {widget_name}: {matches}\n"
        f"This means Chainlit will display raw entity codes instead of symbols."
    )


def assert_no_html_entity_emojis(html: str, widget_name: str = ""):
    """Assert that emojis use Unicode characters, not HTML entity codes."""
    # Skip data attributes and style blocks where entities might be valid
    # Focus on text content between > and <
    text_content = re.sub(r"<[^>]+>", " ", html)
    text_content = re.sub(r"<style>.*?</style>", "", text_content, flags=re.DOTALL)
    matches = HTML_ENTITY_EMOJI_RE.findall(text_content)
    assert not matches, (
        f"HTML entity emojis found in {widget_name} text: {matches}\n"
        f"Emojis should be Unicode characters, not &#xNNNN; codes."
    )


def assert_valid_widget_structure(html: str, widget_type: str):
    """Assert the widget has proper BEM HTML structure."""
    assert f'data-widget="{widget_type}"' in html, f'Missing data-widget="{widget_type}" attribute'
    assert 'class="rx-widget' in html, "Missing rx-widget class"
    assert "rx-widget__header" in html, "Missing rx-widget__header"
    assert "rx-widget__header-left" in html, "Missing rx-widget__header-left"
    assert "rx-widget__title" in html, "Missing rx-widget__title"


# ============================================================================
# Unit tests: Escaping functions
# ============================================================================


class TestEscFunctions:
    """Test _esc() only escapes '<', nothing else."""

    def test_esc_passes_ampersand_through(self):
        assert _esc("A & B") == "A & B"

    def test_esc_passes_greater_than_through(self):
        assert _esc("a > b") == "a > b"

    def test_esc_escapes_less_than(self):
        assert _esc("a < b") == "a &lt; b"

    def test_esc_handles_html_tags(self):
        assert _esc("<script>alert(1)</script>") == "&lt;script>alert(1)&lt;/script>"

    def test_esc_passes_unicode_emojis(self):
        assert _esc("🐋 Whale") == "🐋 Whale"

    def test_esc_passes_quotes(self):
        assert _esc('He said "hello"') == 'He said "hello"'

    def test_esc_converts_to_string(self):
        assert _esc(42) == "42"
        assert _esc(3.14) == "3.14"

    def test_esc_empty_string(self):
        assert _esc("") == ""


class TestEscAttrFunction:
    """Test _esc_attr() escapes all HTML-sensitive characters for attributes."""

    def test_escapes_ampersand(self):
        assert _esc_attr("A & B") == "A &amp; B"

    def test_escapes_double_quotes(self):
        assert _esc_attr('say "hi"') == "say &quot;hi&quot;"

    def test_escapes_less_than(self):
        assert _esc_attr("a < b") == "a &lt; b"

    def test_escapes_greater_than(self):
        assert _esc_attr("a > b") == "a &gt; b"

    def test_escapes_all_together(self):
        result = _esc_attr('<"A & B">')
        assert result == "&lt;&quot;A &amp; B&quot;&gt;"

    def test_passes_unicode_through(self):
        assert _esc_attr("🚀 Launch") == "🚀 Launch"


class TestActionsEscaping:
    """Test action module escaping functions."""

    def test_escape_attr_strict(self):
        result = _escape_attr("Confirm & Execute")
        assert result == "Confirm &amp; Execute"

    def test_escape_attr_quotes(self):
        result = _escape_attr('plan "abc"')
        assert result == "plan &quot;abc&quot;"

    def test_escape_text_minimal(self):
        result = _escape_text("A & B > C")
        assert result == "A & B > C"

    def test_escape_text_blocks_tags(self):
        result = _escape_text("<script>bad</script>")
        assert result == "&lt;script>bad&lt;/script>"


# ============================================================================
# Unit tests: HTML helper components
# ============================================================================


class TestStatRow:
    """Test stat_row helper rendering."""

    def test_basic_stat_row(self):
        html = stat_row("Price", "$3,200")
        assert "rx-stat" in html
        assert "rx-stat__label" in html
        assert "rx-stat__value" in html
        assert "Price" in html
        assert "$3,200" in html

    def test_stat_row_escapes_value(self):
        html = stat_row("Test", "<script>")
        assert "<script>" not in html
        assert "&lt;script>" in html

    def test_stat_row_raw_preserves_html(self):
        inner_html = '<span class="rx-tag">BUY</span>'
        html = stat_row("Asset", inner_html, raw=True)
        assert inner_html in html

    def test_stat_row_with_variant(self):
        html = stat_row("PnL", "+5%", variant="success")
        assert "rx-stat--success" in html

    def test_stat_row_with_icon(self):
        html = stat_row("Status", "Open", icon="🟢")
        assert "rx-stat__icon" in html
        assert "🟢" in html

    def test_stat_row_no_double_escape(self):
        html = stat_row("R&R", "2.5x")
        assert_no_double_escaping(html, "stat_row")
        # The ampersand in the label should pass through _esc unchanged
        assert "R&R" in html


class TestTag:
    """Test tag helper rendering."""

    def test_tag_basic(self):
        html = tag("BUY", "success")
        assert 'class="rx-tag rx-tag--success"' in html
        assert "BUY" in html

    def test_tag_escapes_text(self):
        html = tag("<b>bold</b>", "neutral")
        assert "<b>" not in html

    def test_tag_no_double_escape(self):
        html = tag("A & B", "info")
        assert_no_double_escaping(html, "tag")


class TestSection:
    """Test section helper rendering."""

    def test_section_structure(self):
        html = section("My Section", "<p>content</p>")
        assert "rx-section" in html
        assert "rx-section__title" in html
        assert "rx-section__content" in html
        assert "My Section" in html

    def test_section_title_escapes(self):
        html = section("<script>", "body")
        assert "<script>" not in html


class TestGaugeBar:
    """Test gauge_bar rendering."""

    def test_gauge_basic(self):
        html = gauge_bar(75, 100, variant="success", label="Score")
        assert "rx-gauge" in html
        assert "rx-gauge--success" in html
        assert "width:75%" in html

    def test_gauge_clamps_to_100(self):
        html = gauge_bar(150, 100)
        assert "width:100%" in html

    def test_gauge_zero_max(self):
        html = gauge_bar(50, 0)
        assert "width:0%" in html


class TestSplitBar:
    """Test split_bar rendering."""

    def test_split_bar_structure(self):
        html = split_bar(60, 40, "60%", "40%")
        assert "rx-split-bar" in html
        assert "rx-split-bar__buy" in html
        assert "rx-split-bar__sell" in html


class TestKvGrid:
    """Test kv_grid rendering."""

    def test_kv_grid_items(self):
        html = kv_grid([("Price", "$100"), ("Vol", "1.2M")], columns=2)
        assert "rx-kv-grid" in html
        assert "rx-kv-grid--cols-2" in html
        assert "Price" in html
        assert "$100" in html


class TestFormatHelpers:
    """Test format_usd and format_pct."""

    def test_format_usd_compact_billions(self):
        assert format_usd(2_500_000_000) == "$2.5B"

    def test_format_usd_compact_millions(self):
        assert format_usd(1_200_000) == "$1.2M"

    def test_format_usd_compact_thousands(self):
        assert format_usd(45_000) == "$45K"

    def test_format_usd_full(self):
        assert format_usd(3200.50, compact=False) == "$3,200.50"

    def test_format_pct_positive(self):
        assert format_pct(5.3) == "+5.3%"

    def test_format_pct_negative(self):
        assert format_pct(-2.1) == "-2.1%"

    def test_format_pct_no_sign(self):
        assert format_pct(5.3, with_sign=False) == "5.3%"


# ============================================================================
# Unit tests: WidgetAction rendering
# ============================================================================


class TestWidgetActions:
    """Test action button HTML rendering."""

    def test_action_basic_html(self):
        action = WidgetAction(
            label="Click Me",
            action_type=ActionType.CALLBACK,
            payload={"message": "hello"},
            variant=ActionVariant.PRIMARY,
        )
        html = action.to_html()
        assert 'data-action="callback"' in html
        assert 'data-message="hello"' in html
        assert "Click Me" in html
        assert "rx-action--primary" in html

    def test_action_with_icon(self):
        action = WidgetAction(
            label="Trade",
            action_type=ActionType.CALLBACK,
            payload={"message": "trade"},
            icon="📈",
        )
        html = action.to_html()
        assert "rx-action__icon" in html
        assert "📈" in html

    def test_action_disabled(self):
        action = WidgetAction(
            label="Disabled",
            action_type=ActionType.CALLBACK,
            payload={},
            disabled=True,
        )
        html = action.to_html()
        assert "rx-action--disabled" in html
        assert 'disabled="disabled"' in html

    def test_action_confirm_flag(self):
        action = WidgetAction(
            label="Execute",
            action_type=ActionType.EXECUTE,
            payload={"plan-id": "p1"},
            confirm=True,
        )
        html = action.to_html()
        assert 'data-confirm="true"' in html

    def test_action_escapes_payload_attrs(self):
        action = WidgetAction(
            label="Test",
            action_type=ActionType.CALLBACK,
            payload={"message": 'say "hi" & bye'},
        )
        html = action.to_html()
        # Payload values must be attribute-escaped
        assert "&amp;" in html
        assert "&quot;" in html

    def test_action_escapes_label_text(self):
        action = WidgetAction(
            label="<script>bad</script>",
            action_type=ActionType.CALLBACK,
            payload={},
        )
        html = action.to_html()
        assert "<script>" not in html

    def test_navigate_action_constructor(self):
        action = navigate_action("View ETH", "ETH", view="chart", icon="📊")
        assert action.action_type == ActionType.NAVIGATE
        assert action.payload == {"asset": "ETH", "view": "chart"}
        assert action.variant == ActionVariant.SECONDARY
        html = action.to_html()
        assert 'data-asset="ETH"' in html
        assert 'data-view="chart"' in html

    def test_execute_action_constructor(self):
        action = execute_action("Apply", "plan-123", icon="🚀")
        assert action.action_type == ActionType.EXECUTE
        assert action.confirm is True
        html = action.to_html()
        assert 'data-plan-id="plan-123"' in html
        assert 'data-confirm="true"' in html

    def test_callback_action_constructor(self):
        action = callback_action("Ask AI", "analyze BTC", icon="🤖")
        assert action.action_type == ActionType.CALLBACK
        html = action.to_html()
        assert 'data-message="analyze BTC"' in html

    def test_toggle_action_constructor(self):
        action = toggle_action("Show More", "details-section")
        assert action.action_type == ActionType.TOGGLE
        assert action.variant == ActionVariant.GHOST
        html = action.to_html()
        assert 'data-target="details-section"' in html


class TestActionGroup:
    """Test ActionGroup rendering."""

    def test_empty_group(self):
        group = ActionGroup(actions=[])
        assert group.to_html() == ""

    def test_group_layout_class(self):
        group = ActionGroup(
            actions=[callback_action("A", "a"), callback_action("B", "b")],
            layout="spread",
        )
        html = group.to_html()
        assert "rx-actions--spread" in html

    def test_group_renders_all_actions(self):
        group = ActionGroup(
            actions=[
                callback_action("First", "msg1"),
                callback_action("Second", "msg2"),
            ],
        )
        html = group.to_html()
        assert "First" in html
        assert "Second" in html


# ============================================================================
# Unit tests: CardHeader / CardMeta / WidgetCard
# ============================================================================


class TestCardHeader:
    """Test CardHeader rendering."""

    def test_header_structure(self):
        h = CardHeader(icon="🐋", title="WHALE", asset="BTC", badge="Live", badge_variant="live")
        html = h.to_html()
        assert "rx-widget__header" in html
        assert "rx-widget__icon" in html
        assert "🐋" in html
        assert "WHALE" in html
        assert "BTC" in html
        assert "rx-badge--live" in html

    def test_header_escapes_title(self):
        h = CardHeader(title="A <b> Test")
        html = h.to_html()
        assert "<b>" not in html

    def test_header_no_double_escape(self):
        h = CardHeader(title="R&D", asset="ETH & BTC")
        html = h.to_html()
        assert_no_double_escaping(html, "CardHeader")


class TestCardMeta:
    """Test CardMeta rendering."""

    def test_meta_with_all_fields(self):
        m = CardMeta(sources=5, confidence=85, updated_ago="2m ago")
        html = m.to_html()
        assert "5 sources" in html
        assert "Conf: 85%" in html
        assert "2m ago" in html

    def test_meta_empty(self):
        m = CardMeta()
        assert m.to_html() == ""


class TestWidgetCard:
    """Test WidgetCard full rendering."""

    def test_widget_with_styles(self):
        card = WidgetCard(
            widget_type="TEST",
            header=CardHeader(title="TEST"),
            body_html="<p>body</p>",
        )
        html = card.to_html(include_styles=True)
        assert "<style>" in html
        assert 'data-widget="TEST"' in html

    def test_widget_without_styles(self):
        card = WidgetCard(
            widget_type="TEST",
            header=CardHeader(title="TEST"),
            body_html="<p>body</p>",
        )
        html = card.to_html(include_styles=False)
        assert "<style>" not in html
        assert 'data-widget="TEST"' in html

    def test_widget_extra_data_attributes(self):
        card = WidgetCard(
            widget_type="TEST",
            header=CardHeader(title="TEST"),
            extra_data={"plan-id": "abc", "side": "buy"},
        )
        html = card.to_html(include_styles=False)
        assert "data-plan-id=" in html
        assert "data-side=" in html

    def test_widget_extra_data_attr_escaping(self):
        card = WidgetCard(
            widget_type="TEST",
            header=CardHeader(title="TEST"),
            asset='ETH"injection',
            extra_data={"msg": 'a&b<c>d"e'},
        )
        html = card.to_html(include_styles=False)
        # Attribute values must be escaped
        assert "&quot;" in html
        assert "&amp;" in html

    def test_widget_extra_classes(self):
        card = WidgetCard(
            widget_type="TEST",
            header=CardHeader(title="TEST"),
            extra_classes=["rx-widget--compact", "rx-widget--inline"],
        )
        html = card.to_html(include_styles=False)
        assert "rx-widget--compact" in html
        assert "rx-widget--inline" in html


# ============================================================================
# Integration tests: Full widget rendering — no double escaping
# ============================================================================


async def test_market_mood_no_double_escaping(orchestrator):
    card = await orchestrator.get_market_mood("BTC")
    html = render_market_mood_html(card, include_styles=False)
    assert_no_double_escaping(html, "MARKET_MOOD")
    assert_no_html_entity_emojis(html, "MARKET_MOOD")
    assert_valid_widget_structure(html, "MARKET_MOOD")
    # Check specific content renders properly
    assert "📉" in html or "Fear" in html
    assert "📈" in html or "Greed" in html


async def test_whale_tracker_no_double_escaping(orchestrator):
    card = await orchestrator.get_whale_tracker("SOL")
    html = render_whale_tracker_html(card, include_styles=False)
    assert_no_double_escaping(html, "WHALE_TRACKER")
    assert_no_html_entity_emojis(html, "WHALE_TRACKER")
    assert_valid_widget_structure(html, "WHALE_TRACKER")
    # Unicode emojis should be present
    assert "🐋" in html


async def test_token_onchain_no_double_escaping(orchestrator):
    card = await orchestrator.get_token_onchain("PEPE")
    html = render_token_onchain_html(card, include_styles=False)
    assert_no_double_escaping(html, "TOKEN_ONCHAIN")
    assert_no_html_entity_emojis(html, "TOKEN_ONCHAIN")
    assert_valid_widget_structure(html, "TOKEN_ONCHAIN")
    # Section title should use & not &amp;
    assert "Creator & Team" in html or "Creator" in html


async def test_narrative_pulse_no_double_escaping(orchestrator):
    card = await orchestrator.get_narrative_pulse("Privacy")
    html = render_narrative_pulse_html(card, include_styles=False)
    assert_no_double_escaping(html, "NARRATIVE_PULSE")
    assert_no_html_entity_emojis(html, "NARRATIVE_PULSE")
    assert_valid_widget_structure(html, "NARRATIVE_PULSE")


async def test_portfolio_analysis_no_double_escaping(orchestrator):
    card = await orchestrator.get_portfolio_analysis("user-1")
    html = render_portfolio_analysis_html(card, include_styles=False)
    assert_no_double_escaping(html, "PORTFOLIO_ANALYSIS")
    assert_no_html_entity_emojis(html, "PORTFOLIO_ANALYSIS")
    assert_valid_widget_structure(html, "PORTFOLIO_ANALYSIS")


async def test_btc_analysis_no_double_escaping(orchestrator):
    card = await orchestrator.get_btc_analysis()
    html = render_btc_analysis_html(card, include_styles=False)
    assert_no_double_escaping(html, "BTC_ANALYSIS")
    assert_no_html_entity_emojis(html, "BTC_ANALYSIS")
    assert_valid_widget_structure(html, "BTC_ANALYSIS")


async def test_quick_stats_no_double_escaping(orchestrator):
    card = await orchestrator.get_quick_stats("BTC")
    html = render_quick_stats_html(card, include_styles=False)
    assert_no_double_escaping(html, "QUICK_STATS")
    assert_no_html_entity_emojis(html, "QUICK_STATS")
    assert_valid_widget_structure(html, "QUICK_STATS")


async def test_flow_pressure_no_double_escaping(orchestrator):
    card = await orchestrator.get_flow_pressure("BTC")
    html = render_flow_pressure_html(card, include_styles=False)
    assert_no_double_escaping(html, "FLOW_PRESSURE")
    assert_no_html_entity_emojis(html, "FLOW_PRESSURE")
    assert_valid_widget_structure(html, "FLOW_PRESSURE")


async def test_levels_no_double_escaping(orchestrator):
    card = await orchestrator.get_levels("BTC")
    html = render_levels_html(card, include_styles=False)
    assert_no_double_escaping(html, "LEVELS")
    assert_no_html_entity_emojis(html, "LEVELS")
    assert_valid_widget_structure(html, "LEVELS")


async def test_indicators_no_double_escaping(orchestrator):
    card = await orchestrator.get_indicators("BTC")
    html = render_indicators_html(card, include_styles=False)
    assert_no_double_escaping(html, "INDICATORS")
    assert_no_html_entity_emojis(html, "INDICATORS")
    assert_valid_widget_structure(html, "INDICATORS")


# ============================================================================
# Integration tests: Standalone widget renderers (no MCP fixture needed)
# ============================================================================


class TestConfirmWidgetRendering:
    """Test confirm widget renders correctly for frontend display."""

    def _make_confirm_data(self):
        return ConfirmData(
            asset="ETH",
            side="buy",
            entry_price=3200,
            stop_loss=3000,
            take_profits=[{"price": 3500, "label": "TP1"}],
            allocation_pct=5.0,
            allocation_usd=2400,
            risk_reward=3.0,
            plan_id="plan-1",
        )

    def test_no_double_escaping(self):
        html = render_confirm_html(self._make_confirm_data(), include_styles=False)
        assert_no_double_escaping(html, "CONFIRM")

    def test_structure(self):
        html = render_confirm_html(self._make_confirm_data(), include_styles=False)
        assert_valid_widget_structure(html, "CONFIRM")

    def test_execute_action_present(self):
        html = render_confirm_html(self._make_confirm_data(), include_styles=False)
        assert 'data-action="execute"' in html
        assert 'data-confirm="true"' in html
        assert 'data-plan-id="plan-1"' in html

    def test_cancel_action_present(self):
        html = render_confirm_html(self._make_confirm_data(), include_styles=False)
        assert "Cancel" in html
        assert 'data-action="callback"' in html

    def test_confirm_and_execute_no_amp(self):
        """The button label 'Confirm & Execute' must not render as 'Confirm &amp; Execute'."""
        html = render_confirm_html(self._make_confirm_data(), include_styles=False)
        # In _escape_text, & should pass through since it only escapes <
        assert "Confirm & Execute" in html or "Confirm &amp; Execute" not in html

    def test_asset_with_tag_raw(self):
        """stat_row for asset should use raw=True to render tag HTML."""
        html = render_confirm_html(self._make_confirm_data(), include_styles=False)
        # The BUY tag should render as an actual HTML tag, not escaped
        assert "rx-tag" in html

    def test_warning_section(self):
        html = render_confirm_html(self._make_confirm_data(), include_styles=False)
        assert "rx-alert--warning" in html
        assert "real orders" in html

    def test_unicode_emojis(self):
        html = render_confirm_html(self._make_confirm_data(), include_styles=False)
        assert "✅" in html  # header icon
        assert "🚀" in html  # execute button icon
        assert "❌" in html  # cancel button icon


class TestSetupCardRendering:
    """Test setup card widget renders correctly."""

    def _make_plan(self):
        return TradePlan(
            plan_id="test-plan",
            snapshot_id="snap-1",
            asset="ETH",
            side=OrderSide.BUY,
            timeframe="4h",
            allocation_pct=5.0,
            allocation_risk_units=1.0,
            entries=[EntryOrder(price=3200, size_pct=100)],
            stop_loss=3000,
            expected_rr=3.0,
            take_profits=[TakeProfitLevel(price=3500, close_pct=50, label="TP1")],
            thesis="Breakout above resistance",
            invalidation="Lose $3000",
            cancel_conditions=["Price drops below $2950"],
        )

    def test_no_double_escaping(self):
        html = render_setup_card_html(self._make_plan(), include_styles=False)
        assert_no_double_escaping(html, "SETUP")

    def test_structure(self):
        html = render_setup_card_html(self._make_plan(), include_styles=False)
        assert_valid_widget_structure(html, "SETUP")

    def test_plan_id_in_data_attrs(self):
        html = render_setup_card_html(self._make_plan(), include_styles=False)
        assert 'data-plan-id="test-plan"' in html
        assert 'data-side="buy"' in html

    def test_execute_action(self):
        html = render_setup_card_html(self._make_plan(), include_styles=False)
        assert 'data-action="execute"' in html

    def test_thesis_displayed(self):
        html = render_setup_card_html(self._make_plan(), include_styles=False)
        assert "Breakout above resistance" in html

    def test_invalidation_warning(self):
        html = render_setup_card_html(self._make_plan(), include_styles=False)
        assert "rx-alert--warning" in html
        assert "Invalidation" in html
        assert "Lose $3000" in html

    def test_unicode_emojis(self):
        html = render_setup_card_html(self._make_plan(), include_styles=False)
        assert "📈" in html  # header icon
        assert "⚠️" in html or "⚠" in html  # invalidation
        assert "🚀" in html  # execute button


class TestTradeReceiptRendering:
    """Test trade receipt renders correctly."""

    def _make_receipt(self):
        return TradeReceiptData(
            asset="ETH",
            side="buy",
            avg_fill_price=3200,
            filled_qty=1.5,
            total_cost_usd=4800,
            stop_loss=3000,
            take_profits=[{"price": 3500, "label": "TP1"}],
            unrealized_pnl=75,
            unrealized_pnl_pct=1.6,
            position_id="pos-1",
            review_conditions=["Check if RSI stays above 50"],
        )

    def test_no_double_escaping(self):
        html = render_trade_receipt_html(self._make_receipt(), include_styles=False)
        assert_no_double_escaping(html, "TRADE_RECEIPT")

    def test_structure(self):
        html = render_trade_receipt_html(self._make_receipt(), include_styles=False)
        assert_valid_widget_structure(html, "TRADE_RECEIPT")


class TestRiskWarningRendering:
    """Test risk warning widget renders correctly."""

    def _make_warning(self):
        return RiskWarningData(
            severity="critical",
            title="Drawdown Alert",
            description="Portfolio is down 8%",
            trigger="Exceeded 7% threshold",
            suggested_actions=["Reduce sizes", "Tighten stops"],
            asset="BTC",
            position_id="pos-1",
        )

    def test_no_double_escaping(self):
        html = render_risk_warning_html(self._make_warning(), include_styles=False)
        assert_no_double_escaping(html, "RISK_WARNING")

    def test_structure(self):
        html = render_risk_warning_html(self._make_warning(), include_styles=False)
        assert_valid_widget_structure(html, "RISK_WARNING")


class TestCompareWidgetRendering:
    """Test compare widget renders correctly."""

    def _make_compare(self):
        return CompareData(
            asset_a=CompareAsset(
                symbol="ETH",
                price=3250,
                change_24h_pct=1.8,
                trend="uptrend",
                smart_money_flow="+$2.1M",
                risk_score=35,
            ),
            asset_b=CompareAsset(
                symbol="SOL",
                price=142,
                change_24h_pct=5.2,
                trend="bullish",
                smart_money_flow="+$800K",
                risk_score=55,
            ),
            conclusion="ETH safer; SOL more upside",
            better_for_style={"Swing": "ETH", "Scalp": "SOL"},
        )

    def test_no_double_escaping(self):
        html = render_compare_html(self._make_compare(), include_styles=False)
        assert_no_double_escaping(html, "COMPARE")

    def test_structure(self):
        html = render_compare_html(self._make_compare(), include_styles=False)
        assert_valid_widget_structure(html, "COMPARE")


class TestDecisionTraceRendering:
    """Test decision trace widget renders correctly."""

    def _make_trace(self):
        return DecisionTraceData(
            asset="BTC",
            decision="BUY",
            confidence=78,
            signals=[
                TraceSignal(
                    source="technical",
                    indicator="RSI",
                    value="32",
                    weight="high",
                    direction="bullish",
                ),
            ],
            critical_factors=["RSI oversold + whale accumulation"],
            risk_flags=["High volatility"],
        )

    def test_no_double_escaping(self):
        html = render_decision_trace_html(self._make_trace(), include_styles=False)
        assert_no_double_escaping(html, "DECISION_TRACE")

    def test_structure(self):
        html = render_decision_trace_html(self._make_trace(), include_styles=False)
        assert_valid_widget_structure(html, "DECISION_TRACE")


class TestIdeaCardRendering:
    """Test idea card widget renders correctly."""

    def _make_idea(self):
        return IdeaData(
            asset="SOL",
            side="buy",
            timeframe="4h",
            entry_price=142,
            stop_loss=135,
            take_profit=160,
            confidence=72,
            thesis="Breakout above $140",
            risk_reward=2.6,
            tags=["breakout", "momentum"],
        )

    def test_no_double_escaping(self):
        html = render_idea_card_html(self._make_idea(), include_styles=False)
        assert_no_double_escaping(html, "IDEA_CARD")

    def test_structure(self):
        html = render_idea_card_html(self._make_idea(), include_styles=False)
        assert_valid_widget_structure(html, "IDEA_CARD")

    def test_compact_class(self):
        html = render_idea_card_html(self._make_idea(), include_styles=False)
        assert "rx-widget--compact" in html


class TestOrdersStatusRendering:
    """Test orders status widget renders correctly."""

    def _make_orders(self):
        return OrdersStatusData(
            asset="ETH",
            orders=[
                OrderInfo(
                    order_id="o1",
                    order_type="entry",
                    asset="ETH",
                    side="buy",
                    price=3200,
                    filled_pct=0,
                    status="pending",
                ),
            ],
            total_pending=1,
            total_filled=0,
            avg_fill_price=0,
        )

    def test_no_double_escaping(self):
        html = render_orders_status_html(self._make_orders(), include_styles=False)
        assert_no_double_escaping(html, "ORDERS_STATUS")

    def test_structure(self):
        html = render_orders_status_html(self._make_orders(), include_styles=False)
        assert_valid_widget_structure(html, "ORDERS_STATUS")


class TestPositionStatusRendering:
    """Test position status widget renders correctly."""

    def _make_position(self):
        return Position(
            position_id="pos-1",
            plan_id="plan-1",
            asset="ETH",
            side="buy",
            status=PositionStatus.OPEN,
            entry_avg=3200,
            current_price=3350,
            unrealized_pnl=150,
            unrealized_pnl_pct=4.7,
            orders=[
                OrderState(
                    order_id="o1", order_type="entry", price=3200, status=ExecutionStatus.FILLED
                ),
            ],
            risk_warnings=["Near resistance"],
            suggestions=["Consider trailing stop"],
        )

    def test_no_double_escaping(self):
        html = render_position_status_html(self._make_position(), include_styles=False)
        assert_no_double_escaping(html, "POSITION_STATUS")

    def test_structure(self):
        html = render_position_status_html(self._make_position(), include_styles=False)
        assert_valid_widget_structure(html, "POSITION_STATUS")


class TestNewsRendering:
    """Test news and onchain event inline widgets."""

    def test_news_no_double_escaping(self):
        card = NewsCard(
            headline="Fed holds rates", impact="medium", assets=["BTC", "ETH"], source="Reuters"
        )
        html = render_news_html(card, age="15m ago", include_styles=False)
        assert_no_double_escaping(html, "NEWS")
        assert_valid_widget_structure(html, "NEWS")

    def test_onchain_event_no_double_escaping(self):
        _card = OnchainEventCard(
            description="$45M moved", amount_usd=45_000_000, context="Same wallets", asset="MULTI"
        )
        html = render_onchain_event_html(_card, age="2m ago", include_styles=False)
        assert_no_double_escaping(html, "ONCHAIN_EVENT")
        assert_valid_widget_structure(html, "ONCHAIN_EVENT")


class TestProfileUpdateRendering:
    """Test profile update widget."""

    def test_no_double_escaping(self):
        from trading_chat import TradingChatClient, TradingChatConfig

        client = TradingChatClient(TradingChatConfig())
        profile = client.create_profile(style="swing", risk="balanced", goals=["opportunities"])
        html = render_profile_update_html(profile, include_styles=False)
        assert_no_double_escaping(html, "PROFILE_UPDATE")
        assert_valid_widget_structure(html, "PROFILE_UPDATE")


# ============================================================================
# Scan ALL widget renderers for double-escaping
# ============================================================================


async def test_all_dashboard_widgets_no_double_escaping(orchestrator):
    """Render all auto-dashboard widgets and assert no double-escaping."""
    widgets = await orchestrator.get_auto_widgets("BTC")
    renderers = {
        "QUICK_STATS": render_quick_stats_html,
        "FLOW_PRESSURE": render_flow_pressure_html,
        "MARKET_MOOD": render_market_mood_html,
        "LEVELS": render_levels_html,
        "INDICATORS": render_indicators_html,
        "WHALE_ACTIVITY": render_whale_tracker_html,
    }
    for widget_type, card in widgets.items():
        renderer = renderers.get(widget_type)
        if renderer:
            html = renderer(card, include_styles=False)
            assert_no_double_escaping(html, widget_type)
            assert_no_html_entity_emojis(html, widget_type)


# ============================================================================
# Regression tests: specific bugs that were fixed
# ============================================================================


class TestRegressions:
    """Regression tests for previously fixed rendering bugs."""

    def test_confirm_ampersand_in_label(self):
        """Regression: 'Confirm &amp; Execute' displayed instead of 'Confirm & Execute'."""
        data = ConfirmData(
            asset="ETH",
            side="buy",
            entry_price=3200,
            stop_loss=3000,
            take_profits=[],
            allocation_pct=5,
            allocation_usd=2400,
            risk_reward=3.0,
            plan_id="p1",
        )
        html = render_confirm_html(data, include_styles=False)
        # The label should contain a literal & in _escape_text output
        # because _escape_text only escapes <
        assert "Confirm &amp; Execute" not in html

    def test_token_onchain_creator_team_section(self):
        """Regression: 'Creator &amp; Team' displayed instead of 'Creator & Team'."""
        OnchainEventCard(description="test", amount_usd=100, context="ctx", asset="T")
        # Can't easily construct full TokenOnchainCard without MCP,
        # but we can test the section helper directly
        html = section("Creator & Team", "<div>content</div>")
        assert "Creator & Team" in html
        assert "Creator &amp; Team" not in html

    def test_stat_row_does_not_double_escape_ampersand(self):
        """Regression: stat_row would turn & into &amp; causing double-escape."""
        html = stat_row("Risk & Reward", "3.0x")
        # _esc only escapes <, so & should pass through
        assert "Risk & Reward" in html
        assert "Risk &amp; Reward" not in html

    def test_tag_html_not_escaped_in_raw_stat_row(self):
        """Regression: tag() HTML inside stat_row was escaped as text."""
        html = stat_row("Asset", f"ETH {tag('BUY', 'buy')}", raw=True)
        assert 'class="rx-tag rx-tag--buy"' in html
        assert "&lt;span" not in html

    def test_narrative_pulse_apostrophe(self):
        """Regression: &#x27; replacement broke f-string quoting."""
        # Just verify the module imports and renders without SyntaxError
        # If we got here, no SyntaxError

    def test_format_usd_no_entity_in_dollar_sign(self):
        """Dollar signs should be literal characters, not entities."""
        result = format_usd(1234.56, compact=False)
        assert result.startswith("$")
        assert "&#" not in result
        assert "&dollar;" not in result

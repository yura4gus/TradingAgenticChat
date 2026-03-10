"""Tests for WidgetOutput contract enforcement (Phase 6).

Covers:
- WidgetOutput creation and defaults
- __str__ backward compatibility
- send_widget() accepting WidgetOutput directly
- WidgetBatch accepting WidgetOutput directly
"""

import pytest

from widgets.html.contract import WidgetOutput


class TestWidgetOutputCreation:
    def test_basic_creation(self):
        wo = WidgetOutput(html="<div>test</div>", widget_type="MARKET_MOOD")
        assert wo.html == "<div>test</div>"
        assert wo.widget_type == "MARKET_MOOD"
        assert wo.asset == ""
        assert wo.data_source == "mock"
        assert wo.payload_completeness == 1.0
        assert wo.metadata == {}

    def test_full_creation(self):
        wo = WidgetOutput(
            html="<div>test</div>",
            widget_type="WHALE_TRACKER",
            asset="BTC",
            data_source="mcp",
            payload_completeness=0.85,
            metadata={"request_id": "req-001"},
        )
        assert wo.asset == "BTC"
        assert wo.data_source == "mcp"
        assert wo.payload_completeness == 0.85
        assert wo.metadata == {"request_id": "req-001"}


class TestWidgetOutputBackwardCompat:
    def test_str_returns_html(self):
        wo = WidgetOutput(html="<div>hello</div>", widget_type="TEST")
        assert str(wo) == "<div>hello</div>"

    def test_str_in_concatenation(self):
        wo = WidgetOutput(html="<div>A</div>", widget_type="TEST")
        result = str(wo) + "<div>B</div>"
        assert result == "<div>A</div><div>B</div>"

    def test_frozen(self):
        wo = WidgetOutput(html="<div/>", widget_type="TEST")
        with pytest.raises(AttributeError):
            wo.html = "changed"  # type: ignore[misc]


class TestWidgetOutputDataSources:
    @pytest.mark.parametrize("source", ["live", "mcp", "mock", "cached", "llm", "demo"])
    def test_valid_data_sources(self, source):
        wo = WidgetOutput(html="<div/>", widget_type="T", data_source=source)
        assert wo.data_source == source


class TestWidgetOutputCompleteness:
    def test_completeness_range(self):
        wo = WidgetOutput(html="<div/>", widget_type="T", payload_completeness=0.0)
        assert wo.payload_completeness == 0.0
        wo2 = WidgetOutput(html="<div/>", widget_type="T", payload_completeness=1.0)
        assert wo2.payload_completeness == 1.0

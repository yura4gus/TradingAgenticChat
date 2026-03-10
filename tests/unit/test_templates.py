"""Tests for use case template matching."""

from templates.registry import TemplateRegistry


def test_sentiment_matching():
    reg = TemplateRegistry()
    template, params = reg.match("what's the sentiment on BTC")
    assert template is not None
    assert template.name == "sentiment"


def test_sentiment_with_dollar_sign():
    reg = TemplateRegistry()
    template, params = reg.match("sentiment on $ETH")
    assert template is not None
    assert template.name == "sentiment"


def test_whale_tracker_matching():
    reg = TemplateRegistry()
    template, _ = reg.match("show whales")
    assert template is not None
    assert template.name == "whale_tracker"


def test_token_safety_matching():
    reg = TemplateRegistry()
    template, params = reg.match("is PEPE safe")
    assert template is not None
    assert template.name == "token_safety"


def test_portfolio_matching():
    reg = TemplateRegistry()
    template, _ = reg.match("analyze my portfolio")
    assert template is not None
    assert template.name == "portfolio_analysis"


def test_daily_alpha_matching():
    reg = TemplateRegistry()
    template, _ = reg.match("today's alpha")
    assert template is not None
    assert template.name == "daily_alpha"


def test_narrative_matching():
    reg = TemplateRegistry()
    template, _ = reg.match("what's trending")
    assert template is not None
    assert template.name == "narrative"


def test_btc_analysis_matching():
    reg = TemplateRegistry()
    template, _ = reg.match("analyze btc")
    assert template is not None
    assert template.name == "btc_analysis"


def test_no_match():
    reg = TemplateRegistry()
    template, _ = reg.match("hello how are you")
    assert template is None


def test_rebalance_requires_deposit():
    reg = TemplateRegistry()
    template, _ = reg.match("rebalance")
    assert template is not None
    assert template.requires_deposit is True

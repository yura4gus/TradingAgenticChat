"""Tests for logging_config.py — structured logging setup and context vars."""

from __future__ import annotations

import json
import logging

from logging_config import (
    _JSONFormatter,
    _TextFormatter,
    bind_trace_id,
    get_logger,
    get_trace_id,
    setup_logging,
)


class TestTraceIdContextVar:
    def test_default_trace_id_is_dash(self):
        assert get_trace_id() == "-"

    def test_bind_and_get_trace_id(self):
        token = bind_trace_id("abc123")
        assert get_trace_id() == "abc123"
        # Reset to default
        from logging_config import _trace_id_var

        _trace_id_var.reset(token)
        assert get_trace_id() == "-"


class TestGetLogger:
    def test_returns_stdlib_logger(self):
        lg = get_logger("test.module")
        assert isinstance(lg, logging.Logger)
        assert lg.name == "test.module"


class TestSetupLogging:
    def test_text_format(self, monkeypatch):
        monkeypatch.setenv("LOG_FORMAT", "text")
        monkeypatch.setenv("LOG_LEVEL", "DEBUG")
        setup_logging()
        root = logging.getLogger()
        assert root.level == logging.DEBUG
        assert len(root.handlers) >= 1
        assert isinstance(root.handlers[-1].formatter, _TextFormatter)

    def test_json_format(self, monkeypatch):
        monkeypatch.setenv("LOG_FORMAT", "json")
        monkeypatch.setenv("LOG_LEVEL", "INFO")
        setup_logging()
        root = logging.getLogger()
        assert isinstance(root.handlers[-1].formatter, _JSONFormatter)

    def test_default_is_text(self, monkeypatch):
        monkeypatch.delenv("LOG_FORMAT", raising=False)
        monkeypatch.delenv("LOG_LEVEL", raising=False)
        setup_logging()
        root = logging.getLogger()
        assert isinstance(root.handlers[-1].formatter, _TextFormatter)


class TestJSONFormatter:
    def test_produces_valid_json(self):
        formatter = _JSONFormatter(datefmt="%Y-%m-%dT%H:%M:%S")
        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Hello %s",
            args=("world",),
            exc_info=None,
        )
        output = formatter.format(record)
        parsed = json.loads(output)
        assert parsed["level"] == "INFO"
        assert parsed["logger"] == "test.logger"
        assert parsed["message"] == "Hello world"
        assert "trace_id" in parsed

    def test_includes_extra_fields(self):
        formatter = _JSONFormatter(datefmt="%Y-%m-%dT%H:%M:%S")
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg="event",
            args=(),
            exc_info=None,
        )
        record.event = "test_event"
        record.asset = "BTC"
        output = formatter.format(record)
        parsed = json.loads(output)
        assert parsed["event"] == "test_event"
        assert parsed["asset"] == "BTC"

    def test_includes_trace_id_from_context(self):
        formatter = _JSONFormatter(datefmt="%Y-%m-%dT%H:%M:%S")
        token = bind_trace_id("trace-xyz")
        try:
            record = logging.LogRecord(
                name="test",
                level=logging.INFO,
                pathname="",
                lineno=0,
                msg="msg",
                args=(),
                exc_info=None,
            )
            output = formatter.format(record)
            parsed = json.loads(output)
            assert parsed["trace_id"] == "trace-xyz"
        finally:
            from logging_config import _trace_id_var

            _trace_id_var.reset(token)


class TestTextFormatter:
    def test_format_without_trace_id(self):
        formatter = _TextFormatter(datefmt="%Y-%m-%dT%H:%M:%S")
        record = logging.LogRecord(
            name="test.module",
            level=logging.WARNING,
            pathname="",
            lineno=0,
            msg="warn msg",
            args=(),
            exc_info=None,
        )
        output = formatter.format(record)
        assert "[WARNING]" in output
        assert "test.module" in output
        assert "warn msg" in output

    def test_format_with_trace_id(self):
        formatter = _TextFormatter(datefmt="%Y-%m-%dT%H:%M:%S")
        token = bind_trace_id("tid-abc")
        try:
            record = logging.LogRecord(
                name="test",
                level=logging.INFO,
                pathname="",
                lineno=0,
                msg="hello",
                args=(),
                exc_info=None,
            )
            output = formatter.format(record)
            assert "tid-abc" in output
        finally:
            from logging_config import _trace_id_var

            _trace_id_var.reset(token)

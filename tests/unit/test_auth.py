"""Tests for chat/auth.py — JWT-like token generation, validation, and input checks."""

from __future__ import annotations

import os
from unittest.mock import patch

from chat.auth import (
    MAX_MESSAGE_LENGTH,
    generate_token,
    require_auth,
    validate_message_length,
    validate_token,
)


class TestGenerateAndValidateToken:
    def test_roundtrip(self):
        token = generate_token("user-1")
        claims = validate_token(token)
        assert claims is not None
        assert claims["sub"] == "user-1"

    def test_extra_claims(self):
        token = generate_token("user-2", extra={"role": "admin"})
        claims = validate_token(token)
        assert claims["role"] == "admin"

    def test_expired_token_rejected(self):
        with patch("chat.auth.time") as mock_time:
            mock_time.time.return_value = 1_000_000
            token = generate_token("user-3")

        with patch("chat.auth.time") as mock_time:
            mock_time.time.return_value = 1_000_000 + 100_000
            claims = validate_token(token)
            assert claims is None

    def test_tampered_payload_rejected(self):
        token = generate_token("user-4")
        parts = token.split(".")
        parts[1] = parts[1][::-1]  # reverse payload
        tampered = ".".join(parts)
        assert validate_token(tampered) is None

    def test_tampered_signature_rejected(self):
        token = generate_token("user-5")
        parts = token.split(".")
        parts[2] = "badsig" + parts[2][6:]
        tampered = ".".join(parts)
        assert validate_token(tampered) is None

    def test_empty_token(self):
        assert validate_token("") is None
        assert validate_token(None) is None

    def test_malformed_token(self):
        assert validate_token("not.a.valid.token.with.extra.parts") is None
        assert validate_token("single") is None
        assert validate_token("two.parts") is None


class TestRequireAuth:
    def test_dev_mode_accepts_all(self):
        """When AUTH_SECRET is not set, all connections are accepted."""
        with patch.dict(os.environ, {"AUTH_SECRET": ""}, clear=False):
            claims = require_auth(None)
            assert claims is not None
            assert claims.get("dev") is True

    def test_dev_mode_placeholder_secret(self):
        with patch.dict(os.environ, {"AUTH_SECRET": "your-secret-key-here"}, clear=False):
            claims = require_auth({})
            assert claims is not None

    def test_production_rejects_no_auth(self):
        with patch.dict(os.environ, {"AUTH_SECRET": "real-production-secret-key"}, clear=False):
            claims = require_auth(None)
            assert claims is None

    def test_production_rejects_bad_token(self):
        with patch.dict(os.environ, {"AUTH_SECRET": "real-production-secret-key"}, clear=False):
            claims = require_auth({"token": "bad-token"})
            assert claims is None

    def test_production_accepts_valid_token(self):
        with patch.dict(os.environ, {"AUTH_SECRET": "real-production-secret-key"}, clear=False):
            token = generate_token("user-prod")
            claims = require_auth({"token": token})
            assert claims is not None
            assert claims["sub"] == "user-prod"


class TestValidateMessageLength:
    def test_short_message_ok(self):
        assert validate_message_length("hello") is None

    def test_empty_message_ok(self):
        assert validate_message_length("") is None

    def test_exact_limit_ok(self):
        msg = "a" * MAX_MESSAGE_LENGTH
        assert validate_message_length(msg) is None

    def test_over_limit_rejected(self):
        msg = "a" * (MAX_MESSAGE_LENGTH + 1)
        error = validate_message_length(msg)
        assert error is not None
        assert "too long" in error.lower()

    def test_multibyte_characters(self):
        # UTF-8 multibyte characters use more bytes than chars
        # A string of emoji that exceeds byte limit but has fewer chars
        msg = "\U0001f600" * (MAX_MESSAGE_LENGTH // 4 + 1)
        if len(msg.encode("utf-8")) > MAX_MESSAGE_LENGTH:
            assert validate_message_length(msg) is not None
        else:
            assert validate_message_length(msg) is None

"""JWT authentication for Socket.IO and HTTP endpoints.

Provides token generation, validation, and middleware for securing
both Socket.IO connections and REST API calls.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time

from logging_config import get_logger

logger = get_logger(__name__)

# Token validity: 24 hours
_TOKEN_TTL = int(os.environ.get("AUTH_TOKEN_TTL", "86400"))

# Maximum message length (bytes)
MAX_MESSAGE_LENGTH = int(os.environ.get("MAX_MESSAGE_LENGTH", "10240"))  # 10 KB


def _get_secret() -> str:
    """Return the AUTH_SECRET, falling back to a dev-only default."""
    secret = os.environ.get("AUTH_SECRET", "").strip()
    if not secret or secret == "your-secret-key-here":
        logger.warning("AUTH_SECRET not configured — using insecure development default")
        return "dev-insecure-secret-do-not-use-in-production"
    return secret


def _sign(payload: str) -> str:
    """HMAC-SHA256 signature for a payload string."""
    return hmac.new(
        _get_secret().encode(), payload.encode(), hashlib.sha256
    ).hexdigest()


def generate_token(user_id: str, *, extra: dict | None = None) -> str:
    """Create a signed JWT-like token (header.payload.signature).

    This is a lightweight alternative to full JWT — no external dependency.
    The token contains user_id, issued-at, expiry, and optional extra claims.
    """
    header = json.dumps({"alg": "HS256", "typ": "RX"}, separators=(",", ":"))
    claims = {
        "sub": user_id,
        "iat": int(time.time()),
        "exp": int(time.time()) + _TOKEN_TTL,
    }
    if extra:
        claims.update(extra)
    payload = json.dumps(claims, separators=(",", ":"))

    import base64

    h = base64.urlsafe_b64encode(header.encode()).rstrip(b"=").decode()
    p = base64.urlsafe_b64encode(payload.encode()).rstrip(b"=").decode()
    s = _sign(f"{h}.{p}")
    return f"{h}.{p}.{s}"


def validate_token(token: str) -> dict | None:
    """Validate token and return claims dict, or None if invalid.

    Returns None (instead of raising) so callers can handle gracefully.
    """
    if not token or not isinstance(token, str):
        return None

    parts = token.split(".")
    if len(parts) != 3:
        return None

    h, p, sig = parts

    # Verify signature
    expected_sig = _sign(f"{h}.{p}")
    if not hmac.compare_digest(sig, expected_sig):
        logger.debug("Token signature mismatch")
        return None

    # Decode payload
    import base64

    try:
        # Re-pad base64
        padded = p + "=" * (4 - len(p) % 4)
        payload_bytes = base64.urlsafe_b64decode(padded)
        claims = json.loads(payload_bytes)
    except Exception:
        logger.debug("Token payload decode failed")
        return None

    # Check expiry
    exp = claims.get("exp", 0)
    if exp and time.time() > exp:
        logger.debug("Token expired")
        return None

    return claims


def require_auth(auth: dict | None) -> dict | None:
    """Validate auth dict from Socket.IO handshake or HTTP request.

    Returns claims if valid, None otherwise.
    In development mode (no AUTH_SECRET configured), accepts all connections.
    """
    secret = os.environ.get("AUTH_SECRET", "").strip()
    is_dev = not secret or secret == "your-secret-key-here"

    if is_dev:
        # Development mode: accept all connections
        return {"sub": "dev-user", "dev": True}

    if not auth:
        return None

    token = auth.get("token", "")
    return validate_token(token)


def validate_message_length(text: str) -> str | None:
    """Validate message length. Returns error message or None if valid."""
    if len(text.encode("utf-8")) > MAX_MESSAGE_LENGTH:
        return f"Message too long. Maximum {MAX_MESSAGE_LENGTH // 1024}KB allowed."
    return None

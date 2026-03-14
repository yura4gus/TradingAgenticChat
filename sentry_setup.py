"""Sentry initialization for the backend.

Reads SENTRY_DSN from environment. If not set, Sentry is silently disabled.

Usage (in app.py, before FastAPI app creation):
    from sentry_setup import init_sentry
    init_sentry()
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)


def init_sentry() -> bool:
    """Initialize Sentry SDK. Returns True if enabled."""
    dsn = os.getenv("SENTRY_DSN", "")
    if not dsn:
        logger.info("SENTRY_DSN not set — Sentry disabled")
        return False

    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.socketio import SocketIOIntegration

        sentry_sdk.init(
            dsn=dsn,
            environment=os.getenv("SENTRY_ENVIRONMENT", "development"),
            release=os.getenv("SENTRY_RELEASE", "ratexai-chat@0.5.0"),
            traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.2")),
            profiles_sample_rate=float(os.getenv("SENTRY_PROFILES_SAMPLE_RATE", "0.1")),
            integrations=[
                FastApiIntegration(transaction_style="endpoint"),
                SocketIOIntegration(),
            ],
            send_default_pii=False,
        )
        logger.info("Sentry initialized (env=%s)", os.getenv("SENTRY_ENVIRONMENT", "development"))
        return True
    except ImportError:
        logger.warning("sentry-sdk not installed — run: pip install 'ratexai-trading-chat[sentry]'")
        return False
    except Exception:
        logger.exception("Sentry init failed")
        return False

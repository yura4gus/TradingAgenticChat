"""Structured logging configuration for RateXAI Trading Chat.

Usage in any module:
    import logging
    logger = logging.getLogger(__name__)

Call `setup_logging()` once at startup (in app.py).
"""

from __future__ import annotations

import logging
import os
import sys


def setup_logging() -> None:
    """Configure structured logging for the application.

    Respects env vars:
        LOG_LEVEL  — DEBUG, INFO, WARNING, ERROR (default: INFO)
        LOG_FORMAT — "json" for structured JSON output (default: text)
    """
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    log_format = os.getenv("LOG_FORMAT", "text").lower()

    if log_format == "json":
        fmt = (
            '{"time":"%(asctime)s","level":"%(levelname)s",'
            '"logger":"%(name)s","message":"%(message)s"}'
        )
    else:
        fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"

    logging.basicConfig(
        level=level,
        format=fmt,
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stderr,
        force=True,
    )

    # Quiet noisy third-party loggers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("chainlit").setLevel(logging.INFO)

"""Optional live-model smoke tests (disabled by default).

Run only when explicitly enabled:
  RUN_LIVE_MODEL_SMOKE=1 ANTHROPIC_API_KEY=... python3 -m pytest \
    --no-cov -m live_model tests/test_live_model_smoke.py
"""

from __future__ import annotations

import asyncio
import os

import pytest

from llm.factory import create_llm_provider

pytestmark = pytest.mark.live_model


def test_sonnet_live_smoke_json_response():
    if os.environ.get("RUN_LIVE_MODEL_SMOKE") != "1":
        pytest.skip("Set RUN_LIVE_MODEL_SMOKE=1 to run live model smoke")

    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        pytest.skip("ANTHROPIC_API_KEY not set")

    provider = create_llm_provider(
        provider_name="claude",
        anthropic_api_key=key,
        claude_model=os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-20250514"),
    )

    async def _run():
        return await provider.generate(
            system="Return JSON only.",
            user_message='{"ping":"pong"}',
            max_tokens=64,
        )

    response = asyncio.run(_run())

    assert response.provider == "claude"
    assert response.text

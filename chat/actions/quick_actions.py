"""Quick action callbacks — welcome screen buttons."""

from __future__ import annotations

import uuid

from chat.action_registry import registry
from chat.actions.template_executor import _execute_template
from chat.billing import run_billed
from chat.handlers import handle_trade_plan
from runtime.session.adapter import session
from runtime.session.state import template_registry
from logging_config import get_logger
from models.asset import Asset
from models.user_profile import UserProfile

logger = get_logger(__name__)


async def _handle_quick_action(action):
    """Handle quick action button clicks from welcome state."""
    profile: UserProfile = session.get("profile")
    asset: Asset = session.get("asset")
    if not profile or not asset:
        return

    route_request_id = uuid.uuid4().hex[:10]

    action_value = action.payload.get("value", "")
    logger.info(
        "Quick action triggered",
        extra={"event": "action_callback", "action": action_value},
    )

    if action.name == "qa_daily_alpha":
        params = {
            "__request_id": route_request_id,
            "__request_kind": "trade_setup",
            "__asset_symbol": asset.symbol,
        }
        await run_billed(
            profile,
            "trade_plan",
            source="quick_action",
            command="daily_alpha",
            request_id=route_request_id,
            idempotency_key=f"quick:{route_request_id}:daily_alpha",
            operation=lambda: handle_trade_plan(asset, profile, params),
        )
        return

    template = template_registry.get(action_value)
    if template:
        params = {
            "__request_id": route_request_id,
            "__request_kind": template.name,
            "__asset_symbol": asset.symbol,
        }
        await _execute_template(template, params, asset, profile)


# Register all quick action variants (each has a unique name for frontend dedup)
@registry.register("quick_action")
async def on_quick_action(action):
    await _handle_quick_action(action)


@registry.register("qa_sentiment")
async def on_qa_sentiment(action):
    await _handle_quick_action(action)


@registry.register("qa_whale_tracker")
async def on_qa_whale_tracker(action):
    await _handle_quick_action(action)


@registry.register("qa_daily_alpha")
async def on_qa_daily_alpha(action):
    await _handle_quick_action(action)


@registry.register("qa_btc_analysis")
async def on_qa_btc_analysis(action):
    await _handle_quick_action(action)


@registry.register("qa_trade_ideas")
async def on_qa_trade_ideas(action):
    await _handle_quick_action(action)


@registry.register("qa_compare")
async def on_qa_compare(action):
    await _handle_quick_action(action)

"""Template executor — used by quick actions and on_message routing.

#6: Handlers called from templates already manage their own process_flow
internally, so we don't add a redundant wrapper here. Legacy
send_request_state calls removed — V2 process_step events from the
handler's process_flow are the canonical state path.
"""

from __future__ import annotations

import uuid

from chat.billing import charge_task, ensure_can_run
from chat.message_bus import bus
from logging_config import get_logger
from models.asset import Asset
from models.user_profile import UserProfile

logger = get_logger(__name__)


async def _execute_template(template, params: dict, asset: Asset, profile: UserProfile):
    """Execute a use case template with credit checks and access control."""
    from chat.handlers import TEMPLATE_HANDLERS

    if not await ensure_can_run(
        profile,
        template.credit_cost,
        requires_deposit=bool(template.requires_deposit),
        deposit_task_type=template.credit_cost,
    ):
        return

    handler = TEMPLATE_HANDLERS.get(template.name)
    if not handler:
        await bus.send_message(f"Template `{template.name}` is not yet implemented.")
        return

    # Use request_id from params if already provided (from router), else generate
    request_id = params.get("__request_id") or uuid.uuid4().hex[:10]
    enriched_params = {
        **params,
        "__request_id": request_id,
        "__request_kind": template.name,
        "__asset_symbol": asset.symbol,
    }

    # #6: Handler manages its own process_flow — no legacy send_request_state
    await handler(asset, profile, enriched_params)

    await charge_task(
        profile,
        template.credit_cost,
        source="template",
        command=template.name,
        request_id=request_id,
        idempotency_key=f"template:{request_id}:{template.name}",
        metadata={"template": template.name},
    )


# Re-export for use in app.py router
execute_template = _execute_template

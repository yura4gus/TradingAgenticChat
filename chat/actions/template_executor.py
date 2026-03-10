"""Template executor — used by quick actions and on_message routing."""

from __future__ import annotations

import uuid

from chat.billing import charge_task, ensure_can_run
from chat.handlers import send_request_state
from chat.message_bus import bus
from models.asset import Asset
from models.user_profile import UserProfile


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

    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Collecting context",
        progress=20,
        request_kind=template.name,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )

    enriched_params = {**params, "__request_id": request_id, "__request_kind": template.name, "__asset_symbol": asset.symbol}
    await handler(asset, profile, enriched_params)
    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=template.name,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )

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

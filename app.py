"""RateXAI Trading Chat — FastAPI + Socket.IO Application Bootstrap (V8.0).

Thin entry point: lifecycle hooks, chat profiles, and message routing.
All business logic lives in:
  - runtime/session/state.py — globals, save/restore context, profile
  - chat/services/*          — handle_* functions (dashboard, analyze, etc.)
  - chat/actions/*           — action callback handlers
"""

from __future__ import annotations

import os
import re
import secrets
import signal as _signal
import time
import uuid

from dotenv import load_dotenv

load_dotenv()

from sentry_setup import init_sentry  # noqa: E402

init_sentry()

import socketio
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Import chat package (registers action callbacks via side-effect)
import chat.actions  # noqa: F401
from chat.auth import require_auth, validate_message_length
from chat.command_router import route_command
from chat.database import get_database
from chat.handlers import (
    send_asset_state,
    send_chat_state,
    send_credits_state,
    send_llm_state,
    send_profile_state,
    send_setup_state,
)
from chat.handlers.hydration import send_full_hydration
from chat.message_bus import bus, get_sio_bus
from chat.runtime_guard import validate_runtime_config
from chat.streaming_metrics import set_gauge
from logging_config import bind_trace_id, get_logger, setup_logging
from models.asset import Asset
from models.user_profile import UserProfile
from onboarding.flow import create_default_profile
from runtime.session.adapter import bind_sid, session, unbind_sid
from runtime.session.state import (
    DEFAULT_ASSET_SYMBOL,
    KNOWN_ASSETS,
    get_coin_session,
    get_global_profile,
    init_agent,
    init_session_services,
    rate_limit_allowed,
    resolve_chat_id_to_symbol,
    restore_coin_context,
    save_coin_context,
    shutdown_storage,
    update_profile,
)

setup_logging()
validate_runtime_config()
logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------------------------

app = FastAPI(title="RateXAI Trading Chat", version="8.0.0")

# CORS
_cors_env = os.environ.get("CORS_ALLOWED_ORIGINS", "").strip()
_cors_origins = (
    [o.strip() for o in _cors_env.split(",") if o.strip()]
    if _cors_env
    else ["http://localhost:5175", "http://localhost:3000", "http://localhost:8000"]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files (public/)
_public_dir = os.path.join(os.path.dirname(__file__), "public")
if os.path.isdir(_public_dir):
    app.mount("/public", StaticFiles(directory=_public_dir), name="public")

# Mount v2 API gateway
try:
    from runtime.events.gateway import create_gateway_app

    app.mount("/api/v2", create_gateway_app())
except Exception:
    logger.debug("v2 gateway not mounted (optional)")


# Health endpoints
@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/metrics")
async def metrics():
    from starlette.responses import PlainTextResponse

    from chat.streaming_metrics import render_prometheus

    return PlainTextResponse(render_prometheus(), media_type="text/plain; version=0.0.4")


@app.get("/health/ready")
async def health_ready():
    """Deep readiness check — verifies Redis, storage backend, and MCP connectivity."""
    checks: dict[str, str] = {}

    # Check storage backend (Redis or Memory)
    try:
        from runtime.session.state import _backend

        if hasattr(_backend, "_redis"):
            await _backend._redis.ping()
            checks["redis"] = "ok"
        else:
            checks["storage"] = "memory (ok)"
    except Exception as e:
        checks["redis"] = f"error: {str(e)[:100]}"

    # Check MCP availability
    try:
        from runtime.session.state import mcp

        checks["mcp"] = "ok" if mcp else "not configured"
    except Exception as e:
        checks["mcp"] = f"error: {str(e)[:100]}"

    # Check LLM provider availability
    try:
        from llm.factory import create_llm_provider

        provider = create_llm_provider(
            provider_name=os.environ.get("LLM_PROVIDER", "auto"),
            anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
            qwen_api_key=os.environ.get("QWEN_API_KEY", "not-needed"),
            qwen_base_url=os.environ.get("QWEN_BASE_URL", ""),
            qwen_model=os.environ.get("QWEN_MODEL", "qwen3:8b"),
        )
        checks["llm"] = f"ok ({provider.name})"
    except Exception as e:
        checks["llm"] = f"error: {str(e)[:100]}"

    all_ok = all("error" not in v for v in checks.values())
    status_code = 200 if all_ok else 503
    from starlette.responses import JSONResponse

    return JSONResponse(
        {"status": "ready" if all_ok else "degraded", "checks": checks},
        status_code=status_code,
    )


# Chat profiles endpoint (replaces @cl.set_chat_profiles)
@app.get("/project/settings")
async def project_settings():
    profiles = [
        {"name": asset.symbol, "markdown_description": f"{asset.name} ({asset.pair})"}
        for asset in KNOWN_ASSETS.values()
    ]
    return {
        "chatProfiles": profiles,
        "markdown": "",
        "allowHtml": True,
    }


# Action callback endpoint (used by the React frontend for button clicks)
@app.post("/project/action")
async def handle_action(request: Request):
    data = await request.json()

    # Auth check: validate token from request
    auth_header = request.headers.get("authorization", "")
    token = auth_header.removeprefix("Bearer ").strip() if auth_header else ""
    claims = require_auth({"token": token} if token else data.get("auth"))
    if claims is None:
        from fastapi.responses import JSONResponse

        return JSONResponse({"error": "Authentication required"}, status_code=401)

    action_data = data.get("action", {})
    action_name = action_data.get("name", "")
    action_payload = action_data.get("payload", {})
    client_session_id = data.get("sessionId", "")

    # Resolve client sessionId → Socket.IO sid
    sid = _client_session_map.get(client_session_id, client_session_id)

    from chat.action_registry import registry

    # #3: Actions that perform real work and need process_flow for history
    _FLOW_ACTIONS = {
        "confirm_execute",
        "generate_setup",
        "apply_setup",
        "check_position",
        "show_trace",
        "show_risk_warning",
        "show_dashboard",
        "hot_command",
        "qa_sentiment",
        "qa_whale_tracker",
        "qa_daily_alpha",
        "qa_btc_analysis",
        "qa_trade_ideas",
        "qa_compare",
        "quick_action",
    }

    if sid:
        bind_sid(sid)
        try:
            trace_id = session.get("trace_id") or uuid.uuid4().hex[:12]
            bind_trace_id(trace_id)
            await sio.emit("task_start", to=sid)

            if action_name in _FLOW_ACTIONS:
                from activities.process_flow import process_flow

                _asset = session.get("asset")
                _asset_sym = _asset.symbol if _asset else "BTC"
                _req_id = uuid.uuid4().hex[:10]
                async with process_flow(_req_id, action_name, _asset_sym):
                    await registry.dispatch(action_name, action_payload)
            else:
                await registry.dispatch(action_name, action_payload)

            await sio.emit("task_end", to=sid)
        except KeyError:
            logger.warning("No handler for action: %s", action_name)
        except Exception:
            logger.exception("Error handling action %s", action_name)
            await sio.emit("task_end", to=sid)
        finally:
            unbind_sid()

    return {"ok": True}


# Stub endpoints for frontend compatibility
@app.get("/user")
async def get_user():
    return None


def _extract_auth_token(request: Request) -> str:
    auth_header = request.headers.get("authorization", "")
    token = auth_header.removeprefix("Bearer ").strip() if auth_header else ""
    if not token:
        token = request.query_params.get("token", "")
    return token


async def _resolve_identity_from_request(request: Request) -> tuple[dict | None, dict | None]:
    token = _extract_auth_token(request)
    claims = require_auth({"token": token} if token else None)
    if claims is None:
        return None, None

    db = await get_database()
    if db is None:
        return claims, None

    external_id = str(claims.get("sub") or "")
    identity = await db.bootstrap_user_identity(external_id=external_id, claims=claims)
    return claims, identity


@app.post("/project/threads")
async def get_threads(request: Request):
    from fastapi.responses import JSONResponse

    claims, identity = await _resolve_identity_from_request(request)
    if claims is None:
        return JSONResponse({"error": "Authentication required"}, status_code=401)

    db = await get_database()
    if db is None or not identity:
        return {"data": [], "pageInfo": {"hasNextPage": False}}

    workspace_id = identity.get("workspace_id", "")
    user_id = identity.get("user_id", "")
    limit = int(request.query_params.get("limit", "50") or 50)
    rows = await db.list_v2_threads(
        workspace_id=workspace_id,
        user_id=user_id,
        limit=max(1, min(100, limit)),
    )
    data = [
        {
            "id": str(r.get("chat_id") or r.get("id") or ""),
            "chatId": str(r.get("chat_id") or ""),
            "conversationId": str(r.get("id") or ""),
            "title": r.get("title") or "",
            "assetSymbol": r.get("asset_symbol") or "",
            "status": r.get("status") or "active",
            "lastMessageAt": r.get("last_message_at"),
            "messageCount": int(r.get("message_count") or 0),
            "createdAt": r.get("created_at"),
            "updatedAt": r.get("updated_at"),
        }
        for r in rows
    ]
    return {"data": data, "pageInfo": {"hasNextPage": len(rows) >= limit}}


@app.get("/api/chat/{chat_id}")
async def get_chat_by_id(chat_id: str, request: Request):
    """Resolve a chatId to its asset symbol for URL-based routing.

    Returns {"chatId", "assetSymbol"} so the frontend can pre-select
    the correct token before establishing a Socket.IO connection.
    """
    from fastapi.responses import JSONResponse

    claims, identity = await _resolve_identity_from_request(request)
    if claims is None:
        return JSONResponse({"error": "Authentication required"}, status_code=401)

    db = await get_database()
    workspace_id = identity.get("workspace_id", "") if identity else ""
    if db is not None and workspace_id:
        resolved = await db.resolve_v2_chat(workspace_id=workspace_id, chat_id=chat_id)
        if resolved:
            return {
                "chatId": chat_id,
                "conversationId": str(resolved.get("id") or ""),
                "assetSymbol": resolved.get("asset_symbol") or "",
                "status": resolved.get("status") or "active",
                "title": resolved.get("title") or "",
            }

    # Resolve chatId → asset symbol by scanning known assets
    # This requires a temporary session binding for storage access
    temp_sid = f"resolve-{chat_id}"
    bind_sid(temp_sid)
    try:
        if hasattr(session, "create"):
            session.create(temp_sid)
        user_id = claims.get("sub") or "anon"
        session.set("user_id", user_id)
        symbol = await resolve_chat_id_to_symbol(chat_id)
    finally:
        unbind_sid()
        if hasattr(session, "destroy"):
            session.destroy(temp_sid)

    if not symbol:
        return JSONResponse({"error": "Chat not found"}, status_code=404)

    return {"chatId": chat_id, "assetSymbol": symbol}


@app.get("/api/chat/{chat_id}/messages")
async def get_chat_messages(chat_id: str, request: Request):
    from fastapi.responses import JSONResponse

    claims, identity = await _resolve_identity_from_request(request)
    if claims is None:
        return JSONResponse({"error": "Authentication required"}, status_code=401)

    db = await get_database()
    if db is None or not identity:
        return {
            "data": [],
            "pageInfo": {"hasNextPage": False, "nextCursor": ""},
            "chatId": chat_id,
        }

    workspace_id = identity.get("workspace_id", "")
    resolved = await db.resolve_v2_chat(workspace_id=workspace_id, chat_id=chat_id)
    if not resolved:
        return JSONResponse({"error": "Chat not found"}, status_code=404)

    conversation_id = str(resolved.get("id") or "")
    cursor = request.query_params.get("cursor", "")
    cursor_created_at = None
    cursor_message_id = None
    if cursor and "|" in cursor:
        cursor_created_at, cursor_message_id = cursor.split("|", 1)

    limit = int(request.query_params.get("limit", "50") or 50)
    started_at = time.perf_counter()
    rows = await db.list_v2_messages_paginated(
        conversation_id=conversation_id,
        workspace_id=workspace_id,
        cursor_created_at=cursor_created_at,
        cursor_message_id=cursor_message_id,
        limit=max(1, min(200, limit)),
    )
    set_gauge("db_read_history_ms", (time.perf_counter() - started_at) * 1000.0, endpoint="chat")
    next_cursor = ""
    if rows:
        last = rows[-1]
        next_cursor = f"{last.get('created_at')}|{last.get('id')}"

    return {
        "data": rows,
        "chatId": chat_id,
        "conversationId": conversation_id,
        "pageInfo": {
            "hasNextPage": len(rows) >= limit,
            "nextCursor": next_cursor,
        },
    }


@app.get("/api/messages/{conversation_id}")
async def get_messages(conversation_id: str, request: Request):
    """Return persisted messages for reconnect/page refresh hydration."""
    from fastapi.responses import JSONResponse

    auth_header = request.headers.get("authorization", "")
    token = auth_header.removeprefix("Bearer ").strip() if auth_header else ""
    if not token:
        token = request.query_params.get("token", "")
    claims = require_auth({"token": token} if token else None)
    if claims is None:
        return JSONResponse({"error": "Authentication required"}, status_code=401)

    db = await get_database()
    if not db:
        return {"data": [], "conversationId": conversation_id}

    external_id = str(claims.get("sub") or "")
    identity = await db.bootstrap_user_identity(external_id=external_id, claims=claims)
    workspace_id = identity.get("workspace_id", "") if identity else ""
    if not workspace_id:
        return JSONResponse({"error": "Workspace not found"}, status_code=403)

    started_at = time.perf_counter()
    messages = await db.list_v2_messages(
        conversation_id=conversation_id,
        workspace_id=workspace_id,
        limit=200,
    )
    set_gauge(
        "db_read_history_ms",
        (time.perf_counter() - started_at) * 1000.0,
        endpoint="conversation",
    )
    return {"data": messages, "conversationId": conversation_id}


# ---------------------------------------------------------------------------
# Socket.IO server
# ---------------------------------------------------------------------------

sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins=_cors_origins,
    logger=False,
    engineio_logger=False,
)

# Attach sio to the message bus
get_sio_bus().attach_sio(sio)

# Wrap FastAPI app with Socket.IO ASGI middleware
sio_app = socketio.ASGIApp(sio, other_asgi_app=app, socketio_path="/ws/socket.io")


# ---------------------------------------------------------------------------
# Socket.IO event handlers
# ---------------------------------------------------------------------------


# Map client-side sessionId (UUID) → Socket.IO sid
_client_session_map: dict[str, str] = {}

# Per-sid set of seen idempotency keys (prevents duplicate message processing)
_seen_message_ids: dict[str, set[str]] = {}
_SEEN_IDS_MAX = 200  # max keys per session before pruning


@sio.on("connect")
async def on_connect(sid, environ, auth=None):
    """Client connected — initialize session with auth validation."""
    auth = auth or {}
    logger.info(
        "Socket.IO connect",
        extra={
            "event": "sio_connect",
            "sid": sid,
            "auth_has_token": bool(auth.get("token")),
            "auth_has_session_id": bool(auth.get("sessionId")),
            "auth_has_chat_profile": bool(auth.get("chatProfile")),
            "auth_has_user_env": bool(auth.get("userEnv")),
        },
    )

    # Validate authentication
    claims = require_auth(auth)
    if claims is None:
        logger.warning(
            "Socket.IO auth rejected",
            extra={
                "event": "sio_auth_rejected",
                "sid": sid,
                "auth_has_token": bool(auth.get("token")),
                "auth_has_session_id": bool(auth.get("sessionId")),
            },
        )
        raise ConnectionRefusedError("Authentication required")

    chat_profile = auth.get("chatProfile", "")
    if chat_profile:
        try:
            from urllib.parse import unquote

            chat_profile = unquote(chat_profile)
        except Exception:
            pass

    user_env_str = auth.get("userEnv", "{}")
    try:
        import json

        user_env = json.loads(user_env_str) if isinstance(user_env_str, str) else {}
    except Exception:
        user_env = {}

    # Generate server-side session ID (never trust client-provided IDs)
    server_session_id = secrets.token_urlsafe(32)
    client_session_id = auth.get("sessionId", "")
    if client_session_id:
        _client_session_map[client_session_id] = sid

    # Evict stale entries from _client_session_map to prevent unbounded growth
    _CLIENT_SESSION_MAP_MAX = 10_000
    if len(_client_session_map) > _CLIENT_SESSION_MAP_MAX:
        excess = len(_client_session_map) - (_CLIENT_SESSION_MAP_MAX // 2)
        for key in list(_client_session_map)[:excess]:
            _client_session_map.pop(key, None)

    # Create session store
    adapter = session
    if hasattr(adapter, "create"):
        adapter.create(sid)

    # Bind sid and initialize
    bind_sid(sid)
    try:
        external_user_id = claims.get("sub") or server_session_id
        logger.info(
            "Identity bootstrap started",
            extra={"event": "identity_bootstrap_started", "sid": sid},
        )
        bootstrap_user_id = external_user_id
        bootstrap_workspace_id = ""
        db = await get_database()
        if db is not None:
            identity = await db.bootstrap_user_identity(
                external_id=external_user_id,
                claims=claims,
            )
            if identity:
                bootstrap_user_id = identity.get("user_id") or external_user_id
                bootstrap_workspace_id = identity.get("workspace_id") or ""
                logger.info(
                    "Identity bootstrap succeeded",
                    extra={
                        "event": "identity_bootstrap_succeeded",
                        "sid": sid,
                        "user_id": bootstrap_user_id,
                        "workspace_id": bootstrap_workspace_id,
                    },
                )
            else:
                logger.warning(
                    "Identity bootstrap failed",
                    extra={"event": "identity_bootstrap_failed", "sid": sid},
                )

        session.set("chat_profile", chat_profile)
        session.set("user_env", user_env)
        session.set("server_session_id", server_session_id)
        session.set("external_user_id", external_user_id)
        session.set("user_id", bootstrap_user_id)
        if bootstrap_workspace_id:
            session.set("workspace_id", bootstrap_workspace_id)
    finally:
        unbind_sid()


@sio.on("connection_successful")
async def on_connection_successful(sid):
    """Client confirmed connection — run chat_start logic."""
    logger.info(
        "Socket.IO connection_successful", extra={"event": "sio_connection_successful", "sid": sid}
    )
    bind_sid(sid)
    try:
        await _on_chat_start(sid)
    except Exception:
        logger.exception("Error in on_chat_start for %s", sid)
    finally:
        unbind_sid()


async def _on_chat_start(sid: str) -> None:
    """Initialize chat session (replaces @cl.on_chat_start)."""
    trace_id = uuid.uuid4().hex[:12]
    bind_trace_id(trace_id)
    session.set("trace_id", trace_id)
    logger.info("Session started", extra={"event": "session_start"})

    # Save context of the previously active coin (if any)
    prev_asset: Asset | None = session.get("asset")
    if prev_asset and prev_asset.symbol in KNOWN_ASSETS:
        await save_coin_context(prev_asset.symbol)

    # Determine active asset (chatId from URL takes priority)
    user_env = session.get("user_env") or {}
    requested_chat_id = user_env.get("chatId", "")
    selected_asset = user_env.get("selected_asset")
    chat_profile = session.get("chat_profile")

    asset_symbol = DEFAULT_ASSET_SYMBOL
    if requested_chat_id:
        resolved = await resolve_chat_id_to_symbol(requested_chat_id)
        if resolved:
            asset_symbol = resolved
            logger.info("Resolved chatId=%s → %s", requested_chat_id, resolved)
        elif selected_asset in KNOWN_ASSETS:
            asset_symbol = selected_asset
        elif chat_profile in KNOWN_ASSETS:
            asset_symbol = chat_profile
    elif selected_asset in KNOWN_ASSETS:
        asset_symbol = selected_asset
    elif chat_profile in KNOWN_ASSETS:
        asset_symbol = chat_profile
    asset = KNOWN_ASSETS[asset_symbol]

    init_session_services(asset)
    await restore_coin_context(asset_symbol)
    if requested_chat_id:
        try:
            cs = get_coin_session(asset_symbol)
            cs.chat_id = requested_chat_id
            await save_coin_context(asset_symbol)
        except Exception:
            logger.exception("Failed to bind requested chat_id to coin context")

    profile = await get_global_profile()
    first_time = not profile

    if first_time:
        profile = create_default_profile()

    await update_profile(profile)
    await send_chat_state(asset)
    await send_asset_state(asset)
    await send_profile_state(profile)
    await send_credits_state(profile)
    await send_setup_state()
    await send_llm_state()

    # Rehydrate current chat on reconnect/page refresh so assistant messages
    # and widgets are restored immediately without requiring coin switches.
    try:
        await send_full_hydration(asset_symbol)
    except Exception:
        logger.exception("Failed to run full hydration on chat start")

    init_agent(profile)


@sio.on("disconnect")
async def on_disconnect(sid):
    """Client disconnected — persist state, keep user contexts."""
    bind_sid(sid)
    try:
        trace_id = session.get("trace_id") or "-"
        bind_trace_id(trace_id)
        try:
            asset: Asset | None = session.get("asset")
            if asset:
                await save_coin_context(asset.symbol)
            # Do not purge per-user runtime contexts on transient websocket
            # disconnects (page refresh/reconnect). Purging here causes
            # chat_id churn and history loss across refreshes.
            logger.info("Session ended", extra={"event": "session_end"})
        except Exception:
            logger.exception("Error during session cleanup")
    finally:
        unbind_sid()
        # Remove client sessionId mapping and idempotency keys
        for client_id, mapped_sid in list(_client_session_map.items()):
            if mapped_sid == sid:
                _client_session_map.pop(client_id, None)
        _seen_message_ids.pop(sid, None)
        adapter = session
        if hasattr(adapter, "destroy"):
            adapter.destroy(sid)


@sio.on("client_message")
async def on_client_message(sid, data):
    """Handle user message (replaces @cl.on_message)."""
    bind_sid(sid)
    req_id: str | None = None
    try:
        trace_id = session.get("trace_id") or uuid.uuid4().hex[:12]
        bind_trace_id(trace_id)

        message = data.get("message", {}) if isinstance(data, dict) else {}
        text = (message.get("content", "") if isinstance(message, dict) else "").strip()

        # Input validation: reject oversized messages
        length_error = validate_message_length(text)
        if length_error:
            await bus.send_message(length_error)
            return

        # Input validation: reject empty messages
        if not text:
            return

        text_lower = text.lower()

        # FE-3: Idempotency check — reject duplicate messages
        idempotency_key = (data.get("idempotencyKey", "") if isinstance(data, dict) else "").strip()
        if idempotency_key:
            seen = _seen_message_ids.setdefault(sid, set())
            if idempotency_key in seen:
                logger.info(
                    "Duplicate message rejected",
                    extra={"event": "idempotency_reject", "key": idempotency_key},
                )
                return
            seen.add(idempotency_key)
            if len(seen) > _SEEN_IDS_MAX:
                # Prune: keep only last half
                trimmed = list(seen)[-(_SEEN_IDS_MAX // 2) :]
                _seen_message_ids[sid] = set(trimmed)

        profile: UserProfile | None = session.get("profile")
        asset: Asset | None = session.get("asset")

        if not profile or not asset:
            await bus.send_message("Session not ready. Please refresh.")
            return

        user_id = profile.user_id if profile.user_id else "anon"
        if not await rate_limit_allowed(user_id):
            await bus.send_message(
                "You're sending messages too fast. Please wait a moment and try again."
            )
            return

        session.set("chat_mode", "conversation")
        logger.info(
            "Message received",
            extra={
                "event": "message_received",
                "asset": asset.symbol,
                "user_id": user_id,
            },
        )

        # Emit task_start
        await sio.emit("task_start", to=sid)

        # Multi-command split (semicolons, pipes, newlines)
        parts = [p.strip() for p in re.split(r"[;|\n]+", text_lower) if p.strip()]
        if len(parts) > 1:
            from chat.persistence_v2 import persist_user_message
            from runtime.session.state import get_coin_session

            chat_id = get_coin_session(asset.symbol).chat_id
            for part in parts:
                req_id = uuid.uuid4().hex[:10]
                from chat.persistence_v2 import start_assistant_message_stream

                await persist_user_message(
                    content=part,
                    asset_symbol=asset.symbol,
                    chat_id=chat_id,
                    request_id=req_id,
                )
                await start_assistant_message_stream(request_id=req_id)
                await route_command(part, profile, asset, request_id=req_id)
                from chat.persistence_v2 import finalize_assistant_message

                await finalize_assistant_message(request_id=req_id)
            await sio.emit("task_end", to=sid)
            return

        from chat.persistence_v2 import (
            persist_user_message,
            start_assistant_message_stream,
        )
        from runtime.session.state import get_coin_session

        req_id = uuid.uuid4().hex[:10]
        chat_id = get_coin_session(asset.symbol).chat_id
        await persist_user_message(
            content=text_lower,
            asset_symbol=asset.symbol,
            chat_id=chat_id,
            request_id=req_id,
        )
        await start_assistant_message_stream(request_id=req_id)
        await route_command(text_lower, profile, asset, request_id=req_id)
        from chat.persistence_v2 import finalize_assistant_message

        await finalize_assistant_message(request_id=req_id)
        await sio.emit("task_end", to=sid)
    except Exception as exc:
        logger.exception("Error handling message from %s", sid)
        if req_id:
            try:
                from chat.persistence_v2 import fail_assistant_message

                await fail_assistant_message(request_id=req_id, error_text=str(exc)[:300])
            except Exception:
                logger.debug("Failed to mark assistant message as error", exc_info=True)
        await sio.emit("task_end", to=sid)
    finally:
        unbind_sid()


@sio.on("client_log")
async def on_client_log(sid, data):
    """Receive frontend logs and print them to the terminal."""
    import logging

    _fe_logger = logging.getLogger("frontend")
    level = str(data.get("level", "info")).lower() if isinstance(data, dict) else "info"
    message = data.get("message", data) if isinstance(data, dict) else str(data)
    payload = data.get("payload", None) if isinstance(data, dict) else None

    line = f"[FRONTEND] {message}"
    if payload is not None:
        import json as _json

        try:
            line += f" | {_json.dumps(payload, default=str, ensure_ascii=False)}"
        except Exception:
            line += f" | {payload}"

    log_fn = getattr(_fe_logger, level, _fe_logger.info)
    log_fn(line)


@sio.on("clear_session")
async def on_clear_session(sid):
    """Client requested session clear."""
    pass


@sio.on("stop")
async def on_stop(sid):
    """Client requested task stop."""
    pass


# ---------------------------------------------------------------------------
# Graceful shutdown
# ---------------------------------------------------------------------------


# NOTE: _route_command and _route_kind have been moved to chat/command_router.py


def _handle_shutdown(signum: int, _frame: object) -> None:
    import asyncio

    sig_name = _signal.Signals(signum).name
    logger.info(
        "Shutdown signal received",
        extra={"event": "shutdown_signal", "signal": sig_name},
    )
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_shutdown_all())
    except RuntimeError:
        asyncio.run(_shutdown_all())


async def _shutdown_all() -> None:
    """Shut down all shared resources."""
    from mcp_bus.http_pool import close_pool

    await close_pool()
    await shutdown_storage()


_signal.signal(_signal.SIGTERM, _handle_shutdown)
try:
    _signal.signal(_signal.SIGINT, _handle_shutdown)
except (OSError, ValueError):
    pass

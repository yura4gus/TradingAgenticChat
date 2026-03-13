# API Reference

RateXAI Trading Chat exposes a REST API via FastAPI and real-time events via Socket.IO.

## REST Endpoints

### GET /health

Liveness probe. Returns immediately.

```json
{"status": "ok"}
```

### GET /health/ready

Readiness probe. Checks Redis, MCP, and LLM connectivity.

**Response (200):**
```json
{
  "status": "ready",
  "checks": {
    "redis": "ok",
    "mcp": "ok",
    "llm": "ok (Demo)"
  }
}
```

### GET /metrics

Prometheus-style metrics endpoint for backend observability.

**Response:** `text/plain; version=0.0.4`

Key streaming counters/gauges:

- `avro_publish_success_total`
- `avro_publish_failure_total`
- `avro_publish_retry_total`
- `avro_dlq_published_total`
- `avro_publish_last_success_unixtime`
- `avro_publish_event_lag_ms`

### POST /project/threads

Returns chat threads from persisted v2 conversations.

### GET /api/chat/{chat_id}

Resolves a chat id to conversation metadata and asset symbol.

### GET /api/chat/{chat_id}/messages

Cursor-based message history endpoint.

Query params:

- `cursor=<created_at>|<message_id>`
- `limit` (default `50`, max `200`)

### GET /api/messages/{conversation_id}

Returns persisted messages by conversation id (used for reconnect/page refresh hydration).

**Response (503):**
```json
{
  "status": "degraded",
  "checks": {
    "redis": "error: Connection refused",
    "mcp": "ok",
    "llm": "ok (Demo)"
  }
}
```

### GET /project/settings

Returns available chat profiles (assets) and welcome message.

**Response:**
```json
{
  "chatProfiles": [
    {"name": "BTC", "markdown_description": "Bitcoin (BTC/USDT)"},
    {"name": "ETH", "markdown_description": "Ethereum (ETH/USDT)"}
  ],
  "markdown": "Welcome to RateXAI...",
  "allowHtml": true
}
```

### POST /project/action

Execute an action (e.g., confirm trade, show dashboard).

**Headers:**
```
Authorization: Bearer <token>   (optional if auth in body)
```

**Request Body:**
```json
{
  "action": {
    "name": "show_dashboard",
    "payload": {}
  },
  "sessionId": "client-session-id",
  "auth": {"token": "..."}
}
```

**Action Names:**
| Action | Description |
|--------|-------------|
| `confirm_execute` | Confirm and execute a trade plan |
| `generate_setup` | Generate a trade setup |
| `apply_setup` | Apply a pending setup |
| `check_position` | Check position status |
| `show_trace` | Show request trace |
| `show_risk_warning` | Display risk warning |
| `show_dashboard` | Show asset dashboard |
| `hot_command` | Execute a hot command |
| `qa_sentiment` | Market sentiment analysis |
| `qa_whale_tracker` | Whale activity tracking |
| `qa_daily_alpha` | Daily alpha / trade ideas |
| `qa_btc_analysis` | BTC deep analysis |
| `qa_trade_ideas` | AI trade ideas |
| `qa_compare` | Compare assets |
| `quick_action` | Quick action shortcut |

**Response:** `{"ok": true}` or `{"error": "Authentication required"}` (401)

---

## Socket.IO Connection

**Endpoint:** `ws://<host>/ws/socket.io`

**Transport:** WebSocket (preferred) or polling

**Auth payload:**
```json
{
  "token": "<JWT-like token>",
  "chatProfile": "BTC",
  "userEnv": "{\"key\": \"value\"}",
  "sessionId": "client-generated-uuid"
}
```

### Client → Server Events

#### `connection_successful`
Sent by client after receiving `connect` confirmation. Triggers chat initialization.

**Payload:** None

#### `client_message`
Send a user message to the chat.

**Payload:**
```json
{
  "message": {
    "content": "analyze BTC"
  },
  "idempotencyKey": "unique-key-123"
}
```

**Validation:**
- Max message length: 10,240 bytes (UTF-8)
- Empty messages are rejected
- Duplicate `idempotencyKey` values are silently dropped

#### `client_reply`
Reply to an `ask` prompt from the server.

**Payload:** Varies by ask type (text response, selection, etc.)

#### `clear_session`
Request session clear (stub — no-op currently).

#### `stop`
Request task cancellation (stub — no-op currently).

### Server → Client Events

#### `new_message`
Chat message from the assistant.

```json
{
  "id": "msg-uuid",
  "author": "assistant",
  "type": "assistant_message",
  "content": "Here's your BTC analysis...",
  "createdAt": "2026-03-11T12:00:00Z",
  "streaming": false,
  "elements": [],
  "metadata": {}
}
```

#### `element`
Inline element (widget HTML, chart, etc.).

```json
{
  "id": "el-uuid",
  "type": "html",
  "forId": "msg-uuid",
  "content": "<div class='rx-card'>...</div>"
}
```

#### `action`
Actionable button displayed to the user.

```json
{
  "id": "act-uuid",
  "name": "confirm_execute",
  "label": "Execute Trade",
  "forId": "msg-uuid",
  "payload": {"planId": "plan-123"},
  "tooltip": "Confirm and execute this trade plan"
}
```

#### `ask`
Prompt the user for input.

```json
{
  "spec": {
    "type": "text",
    "step_id": "step-uuid",
    "timeout": 120
  },
  "parentId": "msg-uuid"
}
```

#### `ask_timeout`
The ask prompt has timed out. Client should dismiss the input.

#### `task_start`
Processing has begun. Client should show loading indicator.

#### `task_end`
Processing has completed. Client should hide loading indicator.

#### `token_count`
Updated token count for the current session.

**Payload:** `number` (integer)

#### `clear`
Server-initiated session clear. Client should reset all state.

---

## State Events

State events are embedded in `new_message` payloads as `__RX_STATE__:<json>` prefixed strings. The frontend extracts and processes them via `useRuntimeState`.

### `process_state`
Pipeline execution progress.

```json
{
  "event": "process_state",
  "requestId": "req-uuid",
  "requestKind": "dashboard",
  "status": "in_progress|done|stopped",
  "progress": 50,
  "assetSymbol": "BTC",
  "stage": "Building dashboard",
  "mode": "compact|expanded",
  "taskHeader": "Analyzing BTC",
  "compactStatus": "Building dashboard",
  "expandedSteps": ["Collecting context", "Building widgets"],
  "widgetAssemblyStates": ["gathering market snapshot"],
  "finalCompletion": ["Dashboard ready"]
}
```

### `flow_state`
Active flow indicator.

```json
{
  "event": "flow_state",
  "flow": "trade_setup",
  "status": "active|complete",
  "assetSymbol": "BTC",
  "context": "Setting up trade for BTC"
}
```

### `setup_state`
Active trade setups.

```json
{
  "event": "setup_state",
  "assetSymbol": "BTC",
  "setups": [
    {
      "planId": "plan-uuid",
      "asset": "BTC",
      "status": "pending|confirmed|executed|cancelled",
      "side": "buy|sell",
      "entry": 65000.00,
      "target": 70000.00,
      "stop": 62000.00,
      "riskPct": 2.0,
      "expectedRr": 2.5
    }
  ]
}
```

### `credits_state`
User credit balance.

```json
{
  "event": "credits_state",
  "balance": 95,
  "dailyLimit": 100,
  "status": "95/100 credits",
  "tier": "standard",
  "commandCosts": {"dashboard": 0, "analyze": 5, "plan": 8}
}
```

### `asset_state`
Server-side active asset context.

```json
{
  "event": "asset_state",
  "symbol": "BTC",
  "pair": "BTC/USDT",
  "name": "Bitcoin"
}
```

### `profile_state`
User profile metadata.

```json
{
  "event": "profile_state",
  "style": "aggressive",
  "riskProfile": "moderate",
  "goals": ["swing_trading"],
  "subscriptionTier": "standard"
}
```

### `llm_state`
Active LLM provider info.

```json
{
  "event": "llm_state",
  "provider": "Claude",
  "model": "claude-sonnet-4-20250514",
  "available": ["Claude", "Qwen", "Demo"],
  "hint": "Set LLM_PROVIDER env var to switch"
}
```

### `pipeline_run_summary`
Pipeline execution summary with timing metrics.

```json
{
  "event": "pipeline_run_summary",
  "runId": "run-uuid",
  "scenario": "dashboard",
  "assetSymbol": "BTC",
  "status": "success|error",
  "stageMetricsMs": {"context": 120, "widgets": 340},
  "widgetCompleteness": {"dashboard": 0.95},
  "widgetSources": {"dashboard": "live"}
}
```

### `request_record`
Completed request record with cost breakdown.

```json
{
  "event": "request_record",
  "requestId": "req-uuid",
  "requestKind": "dashboard",
  "assetSymbol": "BTC",
  "taskHeader": "BTC Dashboard",
  "status": "done",
  "steps": [{"id": "step-1", "label": "Context", "status": "done", "duration_ms": 120}],
  "agentsUsed": ["Scalper Agent"],
  "sources": ["CoinGecko", "Demo"],
  "durationMs": 1200,
  "creditsCharged": 3
}
```

---

## Feature Flags

Feature flags control runtime behavior without code changes. See `chat/feature_flags.py`.

### Resolution Order

1. Local override (for tests)
2. Redis key `ff:{flag_name}` (if Redis backend attached)
3. Environment variable `FF_{FLAG_NAME}` (uppercased)
4. Default value from `_DEFAULTS`

### Available Flags

| Flag | Default | Description |
|------|---------|-------------|
| `live_execution` | `false` | Enable real trade execution |
| `jinja2_widgets` | `false` | Use Jinja2 templates for widget rendering |
| `llm_queue` | `false` | Route LLM calls through bounded task queue |
| `detailed_cost_breakdown` | `true` | Show detailed cost info in request records |
| `process_flow_v2` | `true` | Use V2 process flow UI |
| `whale_alerts` | `false` | Enable whale activity alerts |
| `debug_state_events` | `false` | Log all state events to console |

### Setting Flags

```bash
# Via environment variable (requires restart)
export FF_LIVE_EXECUTION=true

# Via Redis (instant, no restart)
redis-cli SET "ff:live_execution" "1"
```

### Programmatic Usage

```python
from chat.feature_flags import flags

# Synchronous check
if flags.is_enabled("live_execution"):
    await execute_trade(plan)

# Async check (with Redis lookup)
if await flags.is_enabled_async("live_execution"):
    await execute_trade(plan)

# Runtime toggle
await flags.set_flag("whale_alerts", True)
```

---

## Task Queue

The task queue (`chat/task_queue.py`) provides bounded concurrency for expensive operations.

### Queue Types

| Queue | Concurrency | Env Var |
|-------|-------------|---------|
| `llm` | 3 | `TASK_QUEUE_LLM_CONCURRENCY` |
| `execution` | 2 | `TASK_QUEUE_EXEC_CONCURRENCY` |
| `default` | 10 | `TASK_QUEUE_DEFAULT_CONCURRENCY` |

### Usage

```python
from chat.task_queue import task_queue

result = await task_queue.submit("llm", llm.generate(system=..., user_message=...))
result = await task_queue.submit("execution", financial_layer.execute_plan(plan))
```

### Stats

```python
stats = task_queue.get_stats()
# {"llm": {"submitted": 10, "completed": 9, "failed": 1, "avg_wait_ms": 12.3, ...}, ...}
```

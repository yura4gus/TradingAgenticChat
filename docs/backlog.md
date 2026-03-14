# RateXAI — Implementation Backlog

> Структурированный бэклог на основе [LibreChat research](./research-librechat.md), [Technical Debt Audit](./TECHNICAL_DEBT_AUDIT.md) (99 findings), gap-анализа проекта, [Database Architecture Design](./research/database-architecture-design.md), и бизнес-приоритетов.
> Обновлён: 2026-03-12 | Версия проекта: 0.7.0 | Тесты: 842 (coverage 66.78%)
>
> **Связанные документы:**
> - [TECHNICAL_DEBT_AUDIT.md](./TECHNICAL_DEBT_AUDIT.md) — 99 findings (14 critical, 34 high, 40 medium, 11 low)
> - [STABILIZATION_PLAN.md](./STABILIZATION_PLAN.md) — 31 issues (все resolved в v0.7.0)
> - [UX_POLISH_AUDIT.md](../UX_POLISH_AUDIT.md) — 8 post-Phase 6 UX issues
> - [research-librechat.md](./research-librechat.md) — 1356 строк deep comparison с LibreChat
> - [database-schema-final.md](./research/database-schema-final.md) — **40 tables**, P0/P1 priority, platform-grade schema (v3.0)

---

## Status Legend

| Priority | Meaning | Effort | Days |
|---|---|---|---|
| **P0** | Blocker — до прода | **S** | 1-2 |
| **P1** | Critical — до/сразу после прода | **M** | 3-5 |
| **P2** | Important — post-production | **L** | 5-10 |
| **P3** | Nice-to-have — future | **XL** | 10-20 |

## Already Implemented (не в бэклоге)

| Feature | File | Status |
|---|---|---|
| CI/CD pipeline (lint, test, bandit, pip-audit, coverage) | `.github/workflows/ci.yml` | Done |
| Frontend unit tests (vitest + testing-library) | `frontend-vike/vitest.config.ts` | Done |
| ErrorBoundary (custom React class component) | `frontend-vike/src/components/ErrorBoundary.tsx` | Done |
| CircuitBreaker + retry_with_backoff | `integrations/resilience.py` | Done |
| Structured logging (JSON/text, trace_id, contextvars) | `logging_config.py` | Done |
| EventStore (append-only, idempotent, in-memory) | `runtime/events/event_store.py` | Done |
| Test coverage threshold 66% | `pyproject.toml:69` | Done |
| Load tests (Locust) | `tests/load/locustfile.py` | Done |
| Security scan (bandit + pip-audit in CI) | `.github/workflows/ci.yml` | Done |
| 842 tests (unit + integration + load) | `tests/unit/` (40+), `tests/integration/` (16+), `tests/load/` | Done |
| Handler observability (handler_span, trace_id) | `runtime/requests/context.py` | Done |
| Graceful degradation (MCP→demo, DB→memory, LLM→demo) | `integrations/resilience.py`, `mock/scenarios.py` | Done |
| 15 chat commands, 5 agent personas, 30 widget types | `chat/`, `agents/`, `widgets/` | Done |
| 8 MCP providers | `mcp_bus/` | Done |
| Kubernetes manifests (deployment, service, ingress, HPA, configmap, secrets) | `deploy/k8s/` | Done |
| Health checks (`/health` + `/health/ready` with Redis/MCP/LLM checks) | `app.py` | Done |
| Rate limiting (sliding window, Memory + Redis backends) | `runtime/session/state.py`, `chat/storage.py` | Done |
| JWT auth (HMAC-SHA256, 24h TTL, per-connect + per-message) | `chat/auth.py`, `app.py` | Done |
| CORS configurable via `CORS_ALLOWED_ORIGINS` env | `app.py` | Done |
| Input validation (10KB max, empty rejection, idempotency) | `app.py` | Done |
| Graceful shutdown (SIGTERM/SIGINT handlers) | `app.py:510-536` | Done |
| Sticky sessions (nginx ingress cookie affinity) | `deploy/k8s/ingress.yaml` | Done |
| MCP resilience (circuit breaker + retry per server, 5s timeout) | `integrations/mcp_servers.py` | Done |
| GitLab CI (lint→test→build→deploy-staging→smoke→deploy-prod→widget) | `.gitlab-ci.yml` | Done |
| Production runtime validation (requires AUTH_SECRET, DB, Redis) | `chat/runtime_guard.py` | Done |
| PostgreSQL auto-schema (profiles, credits, history, ledger) | `chat/database.py` | Done |
| DualWriteMessageBus (Socket.IO + EventStore append) | `chat/message_bus.py` | Done |
| Credit tiers (FREE→PREMIUM, daily limits, subscription levels) | `credits/manager.py` | Done |

## Cross-Reference: Technical Debt Audit → Backlog

> Маппинг **критических findings** из [TECHNICAL_DEBT_AUDIT.md](./TECHNICAL_DEBT_AUDIT.md) на задачи бэклога.

| Audit Finding | Severity | Backlog Task | Phase |
|---|---|---|---|
| `append_message()` NEVER CALLED — messages not persisted | CRITICAL | **DB-002** (wire up persistence) | 2 |
| No conversation model — only ephemeral sessions | CRITICAL | **DB-001** (new schema) + **DB-003** (history API) | 2 |
| LLM calls not logged — no token/cost tracking | CRITICAL | **DB-004** (LLM transaction logging) | 2 |
| Missing auth/authorization on endpoints + Socket.IO | CRITICAL | **Partially done** (JWT auth exists). SEC-001 (extend rate limits) + FEAT-004 (RBAC) | 1 + 7 |
| 45% modules zero test coverage (incl. financial execution) | CRITICAL | FE-003 (E2E) + increase unit coverage | 6 |
| ChatView.tsx 756-line monolith | CRITICAL | FE-002 (component architecture) | 6 |
| In-memory session state (won't survive restart) | CRITICAL | ARCH-007 (PostgreSQL EventStore) | 4 |
| No staging environment | CRITICAL | SEC-003 (staging env + Docker prod) | 1 |
| `state_emitters.py` 1030-line god object | CRITICAL | ARCH-003 (middleware extraction) | 3 |
| `TypedSession` 48 properties/methods | CRITICAL | ARCH-003 (middleware extraction) | 3 |
| Duplicated `_demo_plan()` across 5 agents (~350 lines) | CRITICAL | Refactoring (extract BaseAgent template) | Tech debt |
| Hardcoded values / magic numbers | MEDIUM | ARCH-002 (YAML config system) | 3 |

> **Note:** Полный список 99 findings — в [TECHNICAL_DEBT_AUDIT.md](./TECHNICAL_DEBT_AUDIT.md). Задачи бэклога покрывают ~70% critical/high findings. Оставшиеся 30% — refactoring tasks, которые решаются при имплементации основных задач.

---

## Phase 0: Observability & Debugging

> **Priority:** P0 | **Timeline:** Week 1-3 | **Goal:** полная видимость ошибок, performance, system health до прода

### OBS-001: Sentry Backend (self-hosted)

- **Effort:** M | **Deps:** none
- **Что делаем:** Интеграция `sentry-sdk` с FastAPI, asyncpg, Redis, httpx
- **Key files:**
  - `pyproject.toml` — add `sentry-sdk[fastapi]` to dependencies
  - New `runtime/sentry_init.py` — initialization module
  - `logging_config.py` — add Sentry breadcrumb processor
  - Entry point (app startup) — call `init_sentry()`
- **Implementation:**

```python
# runtime/sentry_init.py
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration
from sentry_sdk.integrations.redis import RedisIntegration
from sentry_sdk.integrations.httpx import HttpxIntegration
from sentry_sdk.integrations.asyncpg import AsyncPGIntegration

def init_sentry(dsn: str, environment: str, release: str, traces_sample_rate: float = 0.1):
    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        release=release,
        traces_sample_rate=traces_sample_rate,
        profiles_sample_rate=0.1,
        integrations=[
            FastApiIntegration(transaction_style="endpoint"),
            StarletteIntegration(transaction_style="endpoint"),
            AsyncPGIntegration(),
            RedisIntegration(),
            HttpxIntegration(),
        ],
        send_default_pii=False,
        before_send=_filter_sensitive_data,
    )

def _filter_sensitive_data(event, hint):
    """Strip API keys, JWT tokens, trading credentials."""
    if "extra" in event:
        for key in list(event["extra"].keys()):
            if any(s in key.lower() for s in ("key", "secret", "token", "password")):
                event["extra"][key] = "[REDACTED]"
    return event
```

- **Env vars:** `SENTRY_DSN`, `SENTRY_ENVIRONMENT`, `SENTRY_RELEASE`, `SENTRY_TRACES_SAMPLE_RATE`
- **Socket.IO instrumentation:** Custom spans для `send_message`, `widget_update` events:
  ```python
  with sentry_sdk.start_transaction(op="socket.io", name="send_message") as txn:
      txn.set_tag("agent.persona", persona)
      txn.set_tag("conversation.id", conversation_id)
  ```
- **User context:** `sentry_sdk.set_user({"id": user_id})` после JWT verification

### OBS-002: Sentry Frontend (self-hosted)

- **Effort:** M | **Deps:** none (параллельно с OBS-001)
- **Что делаем:** `@sentry/react` с Session Replay, upgrade существующего ErrorBoundary
- **Key files:**
  - `frontend-vike/package.json` — add `@sentry/react`, `@sentry/vite-plugin`
  - `frontend-vike/src/main.tsx` — `Sentry.init()`
  - `frontend-vike/src/components/ErrorBoundary.tsx` — wrap с `Sentry.ErrorBoundary`
  - `frontend-vike/vite.config.ts` — source maps upload plugin
- **Implementation:**

```typescript
// frontend-vike/src/main.tsx
import * as Sentry from "@sentry/react";

Sentry.init({
  dsn: import.meta.env.VITE_SENTRY_DSN,
  environment: import.meta.env.VITE_SENTRY_ENVIRONMENT,
  release: import.meta.env.VITE_SENTRY_RELEASE,
  integrations: [
    Sentry.browserTracingIntegration(),
    Sentry.replayIntegration({
      maskAllText: false,    // trading data нужна для дебага
      blockAllMedia: false,  // charts важны
    }),
  ],
  tracesSampleRate: 0.1,
  replaysSessionSampleRate: 0.1,   // 10% обычных сессий
  replaysOnErrorSampleRate: 1.0,   // 100% при ошибках
});
```

- **Source maps (self-hosted):**
```typescript
// frontend-vike/vite.config.ts
import { sentryVitePlugin } from "@sentry/vite-plugin";

sentryVitePlugin({
  org: "ratexai",
  project: "ratexai-frontend",
  authToken: process.env.SENTRY_AUTH_TOKEN,
  url: "https://sentry.yourdomain.com",  // self-hosted URL
})
```

- **ErrorBoundary upgrade:** Существующий `ErrorBoundary.tsx` оборачиваем:
```tsx
<Sentry.ErrorBoundary
  fallback={({ error, resetError }) => (
    <div className="rx-error-boundary">
      <span>Something went wrong</span>
      <button onClick={resetError}>Retry</button>
    </div>
  )}
>
  {children}
</Sentry.ErrorBoundary>
```

### OBS-003: Logging → Sentry bridge

- **Effort:** S | **Deps:** OBS-001
- **Что делаем:** Каждый `log.warning+` автоматически → Sentry breadcrumb
- **Key file:** `logging_config.py`
- **Implementation:** Добавить Sentry logging integration при инициализации:
```python
from sentry_sdk.integrations.logging import LoggingIntegration

# В init_sentry():
LoggingIntegration(level=logging.WARNING, event_level=logging.ERROR)
```
- Каждый `logger.warning()` → breadcrumb в Sentry
- Каждый `logger.error()` → Sentry event

### OBS-004: Enriched health checks (extend existing)

- **Effort:** S | **Deps:** none
- **Текущее состояние:** Уже есть `/health` (simple) и `/health/ready` (checks Redis, MCP orchestrator, LLM provider). Возвращает `ready|degraded` + checks.
- **Что добавить:**
  - `GET /health/detailed` — admin-only: DB pool stats, Redis memory usage, MCP per-server statuses, uptime, version, event store count, active Socket.IO sessions
  - PostgreSQL connectivity check в `/health/ready` (если DB подключена)
  - Latency measurement для каждого check (ms)
- **Response extension:**
```json
{
  "status": "ready|degraded|unhealthy",
  "checks": {
    "postgresql": {"status": "ok", "latency_ms": 2},
    "redis": {"status": "ok", "latency_ms": 1},
    "mcp_technical": {"status": "ok", "latency_ms": 45},
    "mcp_onchain": {"status": "unavailable"},
    "llm": {"status": "ok", "provider": "claude"}
  },
  "version": "0.7.0",
  "uptime_seconds": 86400,
  "active_sessions": 42,
  "event_store_count": 1580
}
```

### OBS-005: Prometheus metrics exporter

- **Effort:** M | **Deps:** none
- **Что делаем:** HTTP метрики + custom trading метрики
- **Key files:**
  - `pyproject.toml` — add `prometheus-fastapi-instrumentator`
  - New `runtime/metrics.py` — custom metrics registry
- **Standard metrics** (via instrumentator): request count, duration histogram, in-progress requests
- **Custom trading metrics:**

| Metric | Type | Labels | Описание |
|---|---|---|---|
| `ratexai_agent_execution_seconds` | Histogram | `persona`, `status` | Время выполнения agent pipeline |
| `ratexai_mcp_call_duration_seconds` | Histogram | `provider`, `tool`, `status` | Латентность MCP вызовов |
| `ratexai_mcp_call_total` | Counter | `provider`, `tool`, `status` | Количество MCP вызовов (success/failure) |
| `ratexai_credits_consumed_total` | Counter | `model`, `action_type` | Потреблённые кредиты |
| `ratexai_active_sessions` | Gauge | — | Активные Socket.IO сессии |
| `ratexai_circuit_breaker_state` | Gauge | `circuit_name` | Состояние circuit breakers (0=closed, 1=open, 2=half_open) |
| `ratexai_event_store_total` | Gauge | — | Количество событий в EventStore |

- **Endpoint:** `GET /metrics` (Prometheus scrape format)

### OBS-006: Grafana dashboards

- **Effort:** M | **Deps:** OBS-005
- **Что делаем:** 4 dashboard JSON конфига + Docker compose additions
- **Dashboards:**
  1. **Overview** — request rate, error rate, p50/p95/p99 latency, active sessions
  2. **Agents** — execution time per persona, success rate, top agents by usage
  3. **MCP** — call rate per provider, latency, circuit breaker states, error rate
  4. **Billing** — credits consumed per model, transactions/min, balance distribution
- **Docker compose additions:**
```yaml
# docker-compose.monitoring.yml
services:
  prometheus:
    image: prom/prometheus:v3
    volumes:
      - ./monitoring/prometheus.yml:/etc/prometheus/prometheus.yml
      - prometheus_data:/prometheus
    ports:
      - "9090:9090"

  grafana:
    image: grafana/grafana:11
    volumes:
      - ./monitoring/grafana/dashboards:/var/lib/grafana/dashboards
      - ./monitoring/grafana/provisioning:/etc/grafana/provisioning
      - grafana_data:/var/lib/grafana
    ports:
      - "3001:3000"
    environment:
      GF_SECURITY_ADMIN_PASSWORD: ${GRAFANA_ADMIN_PASSWORD}
```

### OBS-007: Sentry alert rules

- **Effort:** S | **Deps:** OBS-001, OBS-002
- **Что делаем:** Настройка алертов в Sentry UI

| Alert | Condition | Channel | Severity |
|---|---|---|---|
| Unhandled exception | Любая новая unhandled ошибка | Slack + PagerDuty | P0 |
| Error spike | >5% error rate за 5 минут | Slack | P0 |
| Slow API | p95 > 3s на `/api/chat/*` | Slack | P1 |
| MCP failure burst | >3 MCP errors за 1 минуту | Slack | P1 |
| Socket.IO errors | >10 socket errors/min | Slack | P1 |
| Credit anomaly | >100 credit txns/min per user | Slack | P2 |
| Frontend crash rate | >1% session crash rate | Email digest | P2 |

---

## Phase 1: Security Hardening

> **Priority:** P0 | **Timeline:** Week 2-4 | **Goal:** закрыть security gaps до прода

### SEC-001: Per-endpoint rate limiting (enhance existing)

- **Effort:** S | **Deps:** none
- **Текущее состояние:** Уже есть sliding window (10 req/60s per user) с Memory + Redis backends (`runtime/session/state.py`, `chat/storage.py`). Один общий лимитер для всех сообщений.
- **Что делаем:** Расширить до per-endpoint лимитов + добавить response headers
- **Key files:**
  - `runtime/session/state.py` — extend rate limiter factory
  - `app.py` — apply different limits per event type
- **Новые лимиты (поверх существующего):**

| Limiter | Scope | Limit | Описание |
|---|---|---|---|
| `chat_message` | per user | 10/60s | **Уже есть** (keep) |
| `auth_connect` | per IP | 5/min | Brute-force protection (NEW) |
| `billing_purchase` | per user | 5/min | Purchase abuse (NEW) |
| `mcp_tool_call` | per user | 30/min | MCP overload (NEW) |

- **Headers (NEW):** `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`
- **Response:** `429 Too Many Requests` с `Retry-After` header

### SEC-002: Security headers (CORS already configured)

- **Effort:** S | **Deps:** none
- **Текущее состояние:** CORS уже configurable через `CORS_ALLOWED_ORIGINS` env. Prod: `https://app.ratex.ai,https://ratex.ai`
- **Что добавить:** Security headers middleware
- **Key files:** `app.py` (FastAPI middleware)
- **Headers to add:**
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains` (prod only)

### SEC-003: Docker production config + staging environment

- **Effort:** M | **Deps:** none
- **Текущее состояние:** K8s manifests уже есть (`deploy/k8s/`): deployment, service, ingress (sticky sessions), HPA (1-5 replicas, CPU 70%/Mem 80%), configmap, secrets template. Docker compose — только dev (postgres + redis).
- **Что делаем:**
  - `docker-compose.prod.yml` для non-K8s deployments (Railway, VPS)
  - **Staging environment** (CRITICAL из tech debt audit — "No staging, CI deploys directly to prod")
  - Staging K8s namespace (`ratexai-chat-staging`) или separate Railway env
  - Network isolation в Docker compose (frontend ↔ backend ↔ DB)
  - Logging driver: `json-file` с max-size/max-file

### SEC-004: Secrets management

- **Effort:** M | **Deps:** SEC-003
- **Phase 1:** Docker secrets для production compose (не env vars)
- **Phase 2:** JWT key rotation — поддержка двух ключей одновременно (old + new)
- **`detect-secrets`:** baseline scan, добавить в pre-commit hooks
- **CI:** GitHub Actions secrets для SENTRY_DSN, DB_PASSWORD, etc.

### SEC-005: Input validation hardening (extend existing)

- **Effort:** S | **Deps:** none
- **Текущее состояние:** Уже есть max 10KB message length, empty rejection, idempotency dedup (200 keys LRU). DOMPurify на FE.
- **Что добавить:**
  - IDOR prevention: verify user owns conversation/session в REST endpoints
  - WebSocket payload validation через Pydantic models (не только string length)
  - Rate limit abuse detection (repeated 429 → temporary ban)
  - Content moderation hooks (optional, для prod)

---

## Phase 2: Chat Persistence & History (CORE BUG FIX)

> **Priority:** P0 | **Timeline:** Week 2-4 | **Goal:** исправить root cause — `database.append_message()` is dead code, messages never persisted
>
> **Root cause:** `chat/database.py:205` has `append_message()` that is NEVER CALLED anywhere. Messages exist only in frontend Recoil atoms and are lost on page refresh. See [gap analysis](./research/librechat-vs-ratexai-chat-history.md) and [DB architecture design](./research/database-architecture-design.md).

### DB-001: New schema migration (conversations + messages + llm_transactions)

- **Effort:** L | **Deps:** none
- **Проблема:** Существующая `chat_history` (session_id, role, content, created_at) — нет conversation model, нет per-message provider/model, нет lifecycle, нет branching
- **Решение:** Alembic migration → 18 P0 tables по [Database Schema Final](./research/database-schema-final.md)
- **Key tables:**

```sql
-- conversations: container with metadata
conversations (
    id UUID PK, user_id TEXT, title TEXT, asset TEXT,
    endpoint TEXT, model TEXT, parent_app TEXT,  -- "chat"|"wallet"|"defi"|"portfolio"
    external_ref TEXT,  -- Legacy RateXAI reference
    is_archived BOOLEAN, tags TEXT[], metadata JSONB,
    created_at, updated_at, deleted_at  -- soft delete
)

-- messages: full lifecycle, per-message provider/model
messages (
    id UUID PK, message_id TEXT UNIQUE,  -- idempotency key
    conversation_id UUID FK, parent_message_id TEXT,  -- branching
    user_id TEXT, role TEXT, content TEXT, parts JSONB,  -- multimodal
    provider TEXT, model TEXT,
    status TEXT DEFAULT 'created',  -- created→streaming→complete→error
    unfinished BOOLEAN, error BOOLEAN, finish_reason TEXT,
    token_count INT, prompt_tokens INT, completion_tokens INT,
    asset_symbol TEXT, asset_price_at NUMERIC, snapshot_id UUID,
    metadata JSONB, created_at, updated_at
)

-- llm_transactions: append-only audit log, separate from messages
llm_transactions (
    id BIGSERIAL PK, user_id TEXT, conversation_id UUID FK,
    message_id TEXT, request_id TEXT,
    provider TEXT, model TEXT,
    prompt_tokens INT, completion_tokens INT, total_tokens INT,
    cache_read_tokens INT, reasoning_tokens INT,
    raw_cost NUMERIC, credits_charged INT,
    latency_ms INT, time_to_first_token_ms INT,
    status TEXT, context TEXT,  -- "message"|"title_gen"|"summary"|"widget_data"
    metadata JSONB, created_at
)
```

- **Migration tool:** Alembic (not raw DDL). `alembic init` + first migration
- **Backfill:** Stripe's 4-phase pattern: dual-write → backfill → verify → cutover
- **Key files:** New `alembic/`, `alembic.ini`, `alembic/versions/001_conversations_messages_llm.py`

### DB-002: Wire up message persistence in pipeline

- **Effort:** M | **Deps:** DB-001
- **Проблема:** `append_message()` exists in `chat/database.py:205` but is NEVER CALLED — the root cause bug
- **Решение:** 3 integration points:

```
1. app.py:on_client_message() — AFTER validation, BEFORE route_command():
   → db.save_message(conversation_id, user_id, "user", text, status="complete")

2. chat/message_bus.py:send_message() — AFTER Socket.IO emit:
   → db.save_message(conversation_id, user_id, "assistant", content, status="complete")
   → db.save_llm_transaction(provider, model, tokens, latency, ...)

3. chat/message_bus.py:send_widget() — AFTER emit:
   → db.update_message(message_id, parts=[...widget parts...])
```

- **Message lifecycle tracking:**
  - `status: "created"` → saved BEFORE LLM call starts
  - `status: "streaming"` → updated when first chunk arrives (set `unfinished: true`)
  - `status: "complete"` → updated on stream end (set `unfinished: false`, save token counts)
  - `status: "error"` → updated on failure (preserve partial content)
- **Session → Conversation mapping:** On first message, create conversation. Map session_id → conversation_id. Store mapping in session context
- **Key files to modify:**
  - `app.py:468` (after "Message received" log)
  - `chat/message_bus.py:90-99` (SocketIOMessageBus.send_message)
  - `chat/database.py` (rewrite append_message → save_message + update_message)

### DB-003: History loading API + frontend integration

- **Effort:** M | **Deps:** DB-002
- **Проблема:** No endpoint to load history. Frontend `messagesState` resets to `[]` on refresh. `get_session_history()` defined but never called
- **Решение:**

**Backend:**
```python
# REST endpoint
GET /api/chat/conversations                         # list user's conversations
GET /api/chat/conversations/{id}/messages?limit=50   # load message history

# Socket.IO event (for reconnect)
socket.on("load_history", {conversation_id}) →
  → query messages from DB
  → emit("history_loaded", {messages: [...], conversation_id})
```

**Frontend changes:**
- `useChatSession.ts`: On connect, emit `load_history` if resuming conversation
- `useChatSession.ts`: Handle `history_loaded` event → populate `messagesState` from DB
- `chat-atoms.ts`: Add `conversationsState` atom for conversation list
- New `useChatHistory.ts` hook: fetch conversations, switch between them
- **Ключевой принцип LibreChat:** Frontend ALWAYS loads from DB on conversation switch. Never rely on in-memory state

### DB-004: LLM call logging (Transaction model)

- **Effort:** M | **Deps:** DB-001
- **Проблема:** LLM layer (`llm/provider.py`, `llm/factory.py`) has NO logging hooks. No token usage saved. No request/response audit trail
- **Решение:** Hook into LLM pipeline to log every call:

```python
# llm/provider.py — add logging wrapper
async def complete_with_logging(self, messages, **kwargs):
    start = time.monotonic()
    try:
        result = await self._complete(messages, **kwargs)
        await db.save_llm_transaction(
            user_id=ctx.user_id,
            conversation_id=ctx.conversation_id,
            provider=self.provider_name,
            model=self.model,
            prompt_tokens=result.usage.prompt_tokens,
            completion_tokens=result.usage.completion_tokens,
            latency_ms=int((time.monotonic() - start) * 1000),
            status="ok",
            context="message",  # or "title_gen", "summary", etc.
        )
        return result
    except Exception as e:
        await db.save_llm_transaction(..., status="error", error_message=str(e))
        raise
```

- **Every LLM call logged** — including internal calls (title generation, summary, process updates)
- **Token tracking:** Per-call granularity, not just aggregate per-request
- **Key files:** `llm/provider.py`, `llm/factory.py`, new `llm/logging.py`

### DB-005: Context snapshots + financial state tracking

- **Effort:** M | **Deps:** DB-002
- **Проблема:** When LLM says "BTC looks bullish at support", no record of WHAT data it saw
- **Решение:** `context_snapshots` table + `snapshot_id` FK on messages

```sql
context_snapshots (
    id UUID PK, user_id TEXT, asset TEXT,
    price NUMERIC,
    technical JSONB,    -- {indicators, levels, ohlcv_summary}
    onchain JSONB,      -- {quick_stats, whale_flows}
    sentiment JSONB,    -- {fear_greed, social, funding_rate}
    portfolio JSONB,    -- {holdings, total_value}
    sources JSONB,      -- [{provider, freshness, latency_ms}]
    data_mode TEXT,     -- "live"|"demo"|"mixed"
    created_at
)
```

- **When:** Create snapshot before LLM call with financial context
- **Link:** `messages.snapshot_id` → full audit trail
- **Key file:** New `chat/snapshots.py`, modify agent pipeline to create snapshots

---

## Phase 3: Architecture — Type System & Config

> **Priority:** P1 | **Timeline:** Week 4-6 | **Goal:** фундамент для масштабирования

### ARCH-001: Shared type package

- **Effort:** L | **Deps:** none
- **Проблема:** Типы дублируются — Pydantic models в `models/*.py` + TypeScript types в `frontend-vike/src/types/*.ts` — синхронизация вручную
- **Решение:** Единый source of truth
- **Варианты:**
  1. **Zod → codegen:** Zod schemas → `zod-to-json-schema` → `datamodel-codegen` → Pydantic
  2. **Pydantic → codegen:** Pydantic models → JSON Schema → `json-schema-to-typescript` → TS types
  3. **JSON Schema first:** Schema files → генерация в обе стороны
- **Рекомендация:** Вариант 2 (Pydantic first) — у нас уже есть зрелые Pydantic models
- **Key files:**
  - `models/*.py` — source of truth (уже есть)
  - New `scripts/generate-types.sh` — codegen pipeline
  - `frontend-vike/src/types/*.ts` — generated, не редактировать вручную
- **CI integration:** Codegen в CI, fail если generated types не соответствуют models

### ARCH-002: YAML configuration system

- **Effort:** L | **Deps:** none
- **Проблема:** Config hardcoded — менять providers/agents/MCP/credit costs требует деплой
- **Решение:** `ratexai.yaml` по паттерну LibreChat
- **Конфигурируемое:**
```yaml
# ratexai.yaml
providers:
  anthropic:
    models: [claude-sonnet-4-20250514, claude-opus-4-20250514]
    default_model: claude-sonnet-4-20250514
  openai:
    models: [gpt-4o, gpt-4o-mini]

agents:
  analyst:
    model: claude-sonnet-4-20250514
    temperature: 0.3
    credit_cost: 5
  trader:
    model: gpt-4o
    temperature: 0.1
    credit_cost: 10

mcp_servers:
  technical:
    url: ${MCP_TECHNICAL_URL}
    timeout: 30
  wallet:
    url: ${MCP_WALLET_URL}
    timeout: 60
    requires_confirmation: true

rate_limits:
  chat_message: 20/min
  mcp_tool_call: 30/min

credits:
  initial_balance: 100
  auto_refill: true
  refill_amount: 50
  refill_interval: 30d
```
- **Hot reload:** File watcher → re-read config без рестарта (SIGHUP или interval polling)

### ARCH-003: Middleware chain extraction

- **Effort:** M | **Deps:** SEC-001, SEC-002
- **Проблема:** Middleware inline в entry point → сложно масштабировать
- **Решение:** Structured middleware directory:
```
middleware/
├── auth.py              # JWT verification
├── rate_limiting.py     # Per-endpoint rate limiters
├── security_headers.py  # CSP, HSTS, X-Frame-Options
├── cors.py              # CORS configuration
├── validation.py        # Request validation
├── error_handler.py     # Global exception handlers
└── __init__.py          # compose_middleware() function
```
- **Паттерн:** каждый middleware — отдельный файл, `compose_middleware(app)` собирает все

---

## Phase 3: Architecture — Data & Streaming

> **Priority:** P1 | **Timeline:** Week 5-8 | **Goal:** data model improvements + streaming resilience

### ARCH-004: Conversation tree model

- **Effort:** L | **Deps:** none
- **Проблема:** Flat `chat_history` (session_id, role, content, created_at) — нет edit/branch/fork
- **Решение:** `parent_message_id` FK (self-referencing) + PostgreSQL CTE
- **Schema change:**
```sql
ALTER TABLE messages ADD COLUMN parent_message_id UUID REFERENCES messages(id);
ALTER TABLE messages ADD COLUMN is_active_branch BOOLEAN DEFAULT true;
CREATE INDEX idx_messages_parent ON messages(parent_message_id);
```
- **Tree traversal (CTE):**
```sql
WITH RECURSIVE thread AS (
  SELECT * FROM messages WHERE id = :target_message_id
  UNION ALL
  SELECT m.* FROM messages m JOIN thread t ON m.id = t.parent_message_id
)
SELECT * FROM thread ORDER BY created_at;
```
- **Fork modes:** DirectPath, IncludeBranches, IncludeAll
- **API:** `POST /api/chat/conversations/{id}/fork`
- **Migration:** Backfill existing flat messages с sequential parent_message_id

### ARCH-005: Streaming resilience (delta buffer)

- **Effort:** L | **Deps:** ARCH-006
- **Проблема:** При reconnect к Socket.IO — потеря контекста стриминга
- **Решение:**
  - Server-side buffer keyed by `(conversation_id, message_id)`: `{chunks: [], sequence: int}`
  - Client sends `last_received_sequence` при reconnect
  - Server replays missed chunks → resumes from current position
  - Buffer TTL: 5 минут (auto-cleanup)
- **Single instance:** in-memory dict
- **Multi-instance:** Redis Streams (`XADD`/`XREAD`)

### ARCH-006: Socket.IO Redis adapter

- **Effort:** M | **Deps:** none
- **Проблема:** Single instance only — нет горизонтального масштабирования
- **Решение:**
  - `python-socketio` Redis adapter (built-in support)
  - Rooms для per-conversation isolation: `room=f"conv:{conversation_id}"`
  - Namespaces: `/chat` (main), `/admin` (future)
  - Message acknowledgments для critical events (`message_complete`, `widget_update`)

### ARCH-007: PostgreSQL EventStore backend

- **Effort:** M | **Deps:** none
- **Проблема:** `MemoryEventStore` — теряет данные при рестарте, не работает multi-instance
- **Решение:** PostgreSQL backend для `EventStore` ABC
- **Schema:**
```sql
CREATE TABLE events (
  event_id UUID PRIMARY KEY,
  context_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  payload JSONB NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_events_context ON events(context_id, created_at);
```
- Партиционирование по month для performance
- TTL cleanup: cron job удаляет events старше 30 дней

### ARCH-008: Deferred tool loading

- **Effort:** M | **Deps:** none
- **Проблема:** Eager loading всех MCP tools при каждом запросе (все definitions + instances)
- **Решение:** По паттерну LibreChat `ToolService.loadAgentTools({definitionsOnly: true})`
  - При инициализации: загружать только JSON definitions (имя, описание, параметры)
  - При execution: `loadToolsForExecution()` — полный инстанс только нужного tool
  - **Выигрыш:** ~95% сокращение контекста для LLM (отправляем только definitions, не full implementations)

---

## Phase 4b: Data Pipeline Integration

> **Priority:** P1-P2 | **Timeline:** Week 8-12 | **Goal:** connect Iceberg/Spark/Kafka infrastructure to chat service via MCP providers
>
> **Architecture principle:** Chat service NEVER consumes Kafka directly. Spark pre-computes LLM-ready summaries → PostgreSQL/Redis → MCP providers read from there. See [DB Architecture Design §4](./research/database-architecture-design.md).

### DATA-001: LLM-ready summary tables + Spark pipeline

- **Effort:** L | **Deps:** DB-001
- **Проблема:** Raw financial data is too large for LLM context (OHLCV ~15K tokens vs summary ~100 tokens). LLM can't consume Kafka directly
- **Решение:** Spark pre-computes summaries → writes to PostgreSQL → MCP reads from PostgreSQL

```sql
-- Pre-computed summaries (written by Spark, read by MCP)
llm_summaries (
    id UUID PK, asset TEXT, summary_type TEXT,  -- "market_overview"|"ta_signal"|"onchain"
    timeframe TEXT, summary_text TEXT,           -- LLM-ready text ~100 tokens
    structured_data JSONB, key_metrics JSONB,
    data_source TEXT, source_topics TEXT[],
    data_freshness TEXT,  -- "realtime"|"near_rt"|"batch"
    records_analyzed INT,
    valid_from TIMESTAMPTZ, valid_until TIMESTAMPTZ,
    is_current BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ
)
```

- **Freshness tiers:**
  - T1 real-time (<1s): Redis hot cache — prices, orderbook ticks
  - T2 near-RT (1-60s): PostgreSQL — indicators, summaries, alerts
  - T3 batch (hourly/daily): PostgreSQL — historical analysis, holder snapshots
- **Token budget:** Summaries designed for ~100 tokens each. 10 summaries = ~1K tokens vs ~150K raw
- **Key files:** New Spark job scripts (separate repo), `chat/database.py` (read queries)

### DATA-002: Technical analysis tables (indicators + patterns + levels)

- **Effort:** L | **Deps:** DATA-001
- **Проблема:** Currently 13+ indicators computed in memory, no pattern detection, no persistence for S/R levels
- **Решение:** 3 tables written by Spark, queried by MCP technical provider:

```sql
-- Latest indicators per asset/timeframe (Spark writes, MCP reads)
ta_indicators (
    id BIGSERIAL PK, asset TEXT, timeframe TEXT, price NUMERIC,
    rsi, macd, macd_signal, macd_histogram,
    ema_20, ema_50, ema_200, bb_upper, bb_lower, atr,
    volume, volume_sma_20, extra_indicators JSONB,
    overall_signal TEXT,  -- "strong_buy"|"buy"|"neutral"|"sell"|"strong_sell"
    buy_signals INT, sell_signals INT, computed_at TIMESTAMPTZ
)

-- Chart patterns (Spark detects, LLM interprets confluence)
ta_patterns (
    id BIGSERIAL PK, asset TEXT, timeframe TEXT,
    pattern_name TEXT,  -- "head_and_shoulders"|"double_bottom"|...
    pattern_type TEXT,  -- "reversal"|"continuation"
    confidence NUMERIC, probability NUMERIC,
    formation_start TIMESTAMPTZ, formation_end TIMESTAMPTZ,
    key_price NUMERIC, target_price NUMERIC, stop_price NUMERIC,
    status TEXT,  -- "forming"|"confirmed"|"invalidated"
    outcome TEXT, detected_by TEXT DEFAULT 'spark',
    detection_data JSONB, created_at, updated_at
)

-- Support/resistance levels (algorithmically computed)
price_levels (
    id BIGSERIAL PK, asset TEXT, timeframe TEXT,
    price NUMERIC, level_type TEXT,  -- "support"|"resistance"|"pivot"
    strength INT, touches INT, source TEXT,
    first_seen TIMESTAMPTZ, last_tested TIMESTAMPTZ,
    is_active BOOLEAN, broken_at TIMESTAMPTZ,
    metadata JSONB, created_at
)
```

- **Hybrid pattern recognition:** Spark computes deterministically (RSI, MACD, patterns), LLM interprets confluence ("RSI oversold + double bottom forming near strong support = high-probability long setup")
- **Key files:** MCP technical provider → read from these tables instead of computing in-memory

### DATA-003: Kafka topic schema + Protobuf definitions

- **Effort:** M | **Deps:** none (infrastructure prep)
- **Что делаем:** Define Protobuf schemas for all Kafka topics + Confluent Schema Registry
- **Topics defined in [DB Architecture Design §4.1](./research/database-architecture-design.md):**

| Topic Pattern | Описание | Writer | Consumer |
|---|---|---|---|
| `market.prices.*` | Real-time prices | Exchange connectors | Redis cache, Spark |
| `market.ohlcv.*` | OHLCV candles | Exchange connectors | Iceberg, Spark |
| `onchain.transactions.*` | On-chain txns | Blockchain scanners | Spark, Iceberg |
| `onchain.holders.*` | Holder snapshots | Blockchain scanners | Spark |
| `social.trends.*` | Social media trends | Social scrapers | Spark |
| `social.news.*` | News feeds | News aggregators | Spark |
| `ta.indicators.*` | Computed indicators | Spark | PostgreSQL (Kafka Connect sink) |
| `ta.patterns.*` | Detected patterns | Spark | PostgreSQL |
| `ta.levels.*` | S/R levels | Spark | PostgreSQL |
| `chat.events.*` | Chat audit events | Chat service | Iceberg (long-term storage) |
| `chat.llm_usage.*` | LLM usage metrics | Chat service | Prometheus, Iceberg |

- **Schema Registry:** Confluent Schema Registry for schema evolution (BACKWARD compatibility)
- **Key files:** New `schemas/protobuf/` directory with `.proto` definitions

### DATA-004: MCP provider evolution for data pipeline

- **Effort:** L | **Deps:** DATA-001, DATA-002
- **Проблема:** Current MCP providers compute data in-memory (13+ indicators) or return demo data. Need to read from PostgreSQL tables populated by Spark
- **Решение:** Evolve MCP technical provider to read from `ta_indicators`, `ta_patterns`, `price_levels`, `llm_summaries`
- **Current vs target:**

| Data Source | Current State | Target State |
|---|---|---|
| Technical indicators | Computed in-memory (13+ indicators) | Read from `ta_indicators` (Spark-computed) |
| Chart patterns | **MISSING** — no detection | Read from `ta_patterns` (Spark-detected) |
| S/R levels | Simplified in-memory | Read from `price_levels` (algorithmically computed) |
| Blogger/influencer data | **DEMO** stub | Real data via `social.influencers.*` → Spark → `llm_summaries` |
| Social trends | **DEMO** stub | Real data via `social.trends.*` → Spark → `llm_summaries` |
| News | **DEMO** stub | Real data via `social.news.*` → Spark → `llm_summaries` |
| On-chain holder analysis | **DEMO** stub | Real data via `onchain.holders.*` → Spark → `llm_summaries` |
| Knowledge base | **STUB** (empty list) | Real content via RAG (SCALE-002) |

- **MCP tool catalog enrichment:** Add freshness/latency metadata per tool:
```python
tool_definitions = [{
    "name": "get_technical_summary",
    "data_freshness": "near_realtime",  # LLM sees this
    "max_latency_ms": 500,
    "cache_ttl_seconds": 60,
}]
```

### DATA-005: LLM context assembly optimization

- **Effort:** M | **Deps:** DATA-001, DB-005
- **Проблема:** Need to assemble financial context for LLM efficiently — budget ~4K tokens for market data, leave rest for conversation
- **Решение:** Tiered retrieval with pre-computed summaries:

```
LLM Context Budget (~8K tokens for financial data):
├─ Market overview summary     ~100 tokens  (from llm_summaries)
├─ Technical signals summary   ~150 tokens  (from llm_summaries)
├─ Active patterns             ~200 tokens  (from ta_patterns WHERE status='forming')
├─ Key S/R levels              ~100 tokens  (from price_levels WHERE is_active=TRUE)
├─ On-chain summary            ~100 tokens  (from llm_summaries)
├─ Social sentiment summary    ~100 tokens  (from llm_summaries)
├─ User portfolio snapshot     ~200 tokens  (from context_snapshots)
├─ User memory facts           ~200 tokens  (from user_memories, FEAT-006)
└─ Conversation history        ~6-7K tokens (from messages)
```

- **vs raw data approach:** ~100 tokens per summary vs ~15,000 for raw OHLCV = **99% context savings**
- **Key files:** Modify agent pipeline context assembly, `chat/snapshots.py`

---

## Phase 5: MCP & Integrations

> **Priority:** P1-P2 | **Timeline:** Week 6-10 | **Goal:** MCP protocol maturity + wallet

### MCP-001: MCPwallet provider

- **Effort:** L | **Deps:** MCP-002 (рекомендуется, но можно до)
- **Что делаем:** Обернуть существующий wallet access как MCP server
- **Key files:**
  - New `mcp_bus/wallet_provider.py`
  - `mcp_bus/orchestrator.py` — register wallet provider
- **Tools:**

| Tool | Описание | Security |
|---|---|---|
| `wallet_balance` | Баланс кошелька | Read-only, no confirmation |
| `wallet_transactions` | История транзакций | Read-only, no confirmation |
| `wallet_send` | Отправка средств | **Requires user confirmation** |
| `wallet_receive` | Адрес для получения | Read-only |
| `wallet_portfolio` | Portfolio overview | Read-only |

- **Security requirements:**
  - Transaction signing: separate confirmation step через Socket.IO
  - Rate limit: 5 send operations / hour
  - Amount limits: configurable max per transaction
  - Audit log: every wallet operation → event store

### MCP-002: Protocol-focused MCP refactor

- **Effort:** L | **Deps:** none
- **Проблема:** Текущий подход domain-focused (4 hardcoded providers). Будущее: не только трейдинг — новости, wallet, analytics, social
- **Решение:** Protocol-focused abstraction:
```python
# mcp_bus/manager.py
class MCPManager:
    """Registry for any MCP server — not trading-specific."""

    async def register_server(self, name: str, config: MCPServerConfig) -> None: ...
    async def get_connection(self, name: str) -> MCPConnection: ...
    async def list_tools(self) -> list[ToolDefinition]: ...
    async def call_tool(self, server: str, tool: str, params: dict) -> Any: ...
```
- **MCPConnection:** handles connect/disconnect, health check, circuit breaker, retry
- **Config-driven:** servers определяются в `ratexai.yaml`, не в коде (зависит от ARCH-002)
- **Backward compatible:** текущие 4 провайдера работают через новый MCPManager

### MCP-003: Unavailable tool stubs

- **Effort:** S | **Deps:** none
- **Что делаем:** Когда MCP server offline → user-friendly stub
- **Вместо:** Exception / error event
- **Стаб возвращает:** `"Market data service temporarily unavailable. Using last cached data from 5 minutes ago."`
- **Key file:** `mcp_bus/orchestrator.py` — add stub generation logic
- **Интеграция с CircuitBreaker** (`integrations/resilience.py`): когда circuit OPEN → auto-stub

### MCP-004: Per-user MCP isolation

- **Effort:** L | **Deps:** MCP-002
- **Проблема:** Shared MCP connections — все юзеры через одно соединение
- **Решение:**
  - Per-user connection pool (lazy init)
  - Placeholder substitution: `${USER_API_KEY}` в config → реальный ключ при connect
  - 15-min idle timeout → disconnect, reconnect on next request
  - Connection limit per user: configurable (default 5)

---

## Phase 6: Frontend Architecture

> **Priority:** P1-P2 | **Timeline:** Week 8-12 | **Goal:** масштабируемый frontend

### FE-001: State management migration (Recoil → Jotai + React Query)

- **Effort:** L | **Deps:** none
- **Проблема:** Recoil — практически abandoned (last release 2023). Jotai — активно развивается, такая же atomic модель
- **Решение:**
  - **Jotai** для UI state (form inputs, toggles, sidebar, modals)
  - **React Query** (`@tanstack/react-query`) для server state (conversations, billing, MCP status)
  - **Разделение:** Jotai atoms никогда не содержат server data. React Query никогда не хранит UI state
- **Migration path:**
  1. Установить jotai + react-query
  2. Мигрировать Recoil atoms → Jotai atoms (API почти идентичный)
  3. Server-fetched Recoil selectors → React Query `useQuery`
  4. Удалить Recoil
- **Key files:** `frontend-vike/src/lib/chat-atoms.ts` (Recoil atoms → Jotai)

### FE-002: Component architecture scaling

- **Effort:** XL | **Deps:** FE-001, ARCH-001
- **Проблема:** 42 TSX файла в плоской структуре. Сейчас: only widgets. Будущее: Audio transcription, Artifacts (code preview), Monaco editor, MCP UI, Admin
- **Решение:** Structured directory по паттерну LibreChat (26 categories):
```
frontend-vike/src/components/
├── chat/          # ChatView, ChatMessages, ChatInput, ChatHeader, ChatFooter
├── widgets/       # WidgetRenderer, trading cards
├── billing/       # BillingPanel, CreditDisplay
├── settings/      # SettingsPanel
├── pipeline/      # PipelineSummary, ProcessFlowCard
├── traces/        # RequestTraceCard, RequestRecordCard
├── sidebar/       # Sidebar, TokenTabs
├── status/        # ConnectionStatus, ErrorBoundary
├── ui/            # Shared primitives (buttons, modals, tooltips)
├── welcome/       # WelcomeScreen, onboarding
└── [future]/      # audio/, artifacts/, mcp-ui/, admin/
```
- **Lazy loading:** `React.lazy()` для heavy components (Monaco, Artifacts)
- **Barrel exports:** `index.ts` в каждой директории

### FE-003: E2E tests (Playwright)

- **Effort:** L | **Deps:** none
- **Что делаем:** End-to-end тесты для критических user flows
- **Specs:**
  1. `auth.spec.ts` — login, register, token refresh
  2. `chat.spec.ts` — send message, receive stream, widget render
  3. `billing.spec.ts` — credit display, purchase flow
  4. `widgets.spec.ts` — interactive widget actions
  5. `navigation.spec.ts` — sidebar, settings, routing
- **Key files:**
  - New `frontend-vike/playwright.config.ts`
  - New `frontend-vike/e2e/` directory
  - `.github/workflows/ci.yml` — add Playwright job
- **CI:** Run on PR to main, skip on draft PRs

### FE-004: Pre-commit hooks

- **Effort:** S | **Deps:** none
- **Frontend:** Husky + lint-staged
  - On staged `.ts/.tsx`: `tsc --noEmit && eslint`
  - `frontend-vike/package.json` — add `husky`, `lint-staged`
- **Python:** `pre-commit` framework
  - Hooks: `ruff check`, `ruff format --check`, `detect-secrets`
  - New `.pre-commit-config.yaml`

---

## Phase 7: Post-Production Features

> **Priority:** P2 | **Timeline:** after stable prod launch

### FEAT-001: Admin dashboard

- **Effort:** XL | **Deps:** FEAT-004 (RBAC)
- **Pages:**
  - Users: list, search, ban/unban, credit management, usage stats
  - Conversations: browse, moderate, delete
  - Usage analytics: tokens consumed, active users, popular agents
  - System: MCP health, rate limit stats, circuit breaker states
- **Tech:** Отдельный `/admin` route, protected by admin role. Recharts для графиков. Socket.IO `/admin` namespace для real-time stats

### FEAT-002: File upload & document processing

- **Effort:** L | **Deps:** none
- **Storage:** Local filesystem (dev) → S3 (prod)
- **Supported:** PDF (financial reports), CSV (market data), images (chart screenshots)
- **Pipeline:** Upload → validate (size, type) → store → extract text → inject into agent context
- **Security:** Virus scan consideration, file size limits (10MB default)

### FEAT-003: Multi-provider AI abstraction

- **Effort:** L | **Deps:** ARCH-002 (YAML config)
- **Что делаем:** Abstract LLM interface для fallback + per-model credit pricing
- **Interface:**
```python
class LLMProvider(ABC):
    async def complete(self, messages, model, **kwargs) -> AsyncGenerator[str, None]: ...
    def get_credit_cost(self, model: str, input_tokens: int, output_tokens: int) -> int: ...
```
- **Providers:** Anthropic, OpenAI, Google (SDKs уже installed)
- **Fallback chain:** primary → secondary → error
- **Per-agent model config:** через `ratexai.yaml` (ARCH-002)

### FEAT-004: RBAC (bitmask permissions)

- **Effort:** L | **Deps:** none
- **Roles:** `admin`, `trader`, `analyst`, `viewer`
- **Bitmask:** efficient permission checking
```python
PERMISSIONS = {
    "conversations:read": 1 << 0,
    "conversations:write": 1 << 1,
    "agents:use": 1 << 2,
    "mcp:call": 1 << 3,
    "admin:access": 1 << 4,
    "billing:manage": 1 << 5,
}
```
- **FastAPI dependency:** `require_permission("conversations:write")`
- **Database:** `roles` + `user_roles` tables

### FEAT-005: Conversation search

- **Effort:** M | **Deps:** ARCH-004 (tree model)
- **PostgreSQL full-text search:** `tsvector` + `GIN` index
```sql
ALTER TABLE messages ADD COLUMN search_vector tsvector
  GENERATED ALWAYS AS (to_tsvector('english', content)) STORED;
CREATE INDEX idx_messages_search ON messages USING GIN(search_vector);
```
- **API:** `GET /api/chat/search?q=bitcoin+analysis&persona=analyst&from=2026-01-01`
- **Upgrade path:** MeiliSearch если PostgreSQL FTS недостаточно по скорости

### FEAT-006: User Memory

- **Effort:** L | **Deps:** none
- **Что делаем:** AI запоминает факты о пользователе между сессиями
- **Examples:**
  - "My risk tolerance is conservative" → persists
  - "I mainly trade ETH and BTC" → persists
  - "Use technical analysis for my setups" → persists
- **Storage:** `user_memories` table: (user_id, fact, embedding, created_at)
- **Retrieval:** Embedding similarity search при каждом запросе → inject top-k facts в agent context
- **Management:** User can view/delete memories in Settings

### FEAT-007: Per-model credit multipliers

- **Effort:** M | **Deps:** FEAT-003
- **Проблема:** 1 credit = 1 action (flat). Разные модели стоят по-разному
- **Решение:** Per-model pricing по паттерну LibreChat

| Model | Input multiplier | Output multiplier |
|---|---|---|
| claude-opus | 15x | 75x |
| claude-sonnet | 3x | 15x |
| gpt-4o | 5x | 15x |
| gpt-4o-mini | 0.15x | 0.6x |

- **Base:** 1000 credits = $0.001 (or configurable)
- **Balance check:** Lenient — проверяем только prompt tokens, разрешаем deficit от completion
- **Auto-refill:** Check during spend validation (не по расписанию)
- **150-token buffer:** Резерв для auto-titling conversations

---

## Phase 8: Future Scale

> **Priority:** P3 | **Timeline:** 3-6 months post-launch

### SCALE-001: Helm charts (wrap existing K8s manifests)

- **Effort:** M | **Deps:** none
- **Текущее состояние:** Raw K8s manifests в `deploy/k8s/` (deployment, service, ingress, HPA, configmap, secret). ArgoCD-managed.
- **Что делаем:** Templating существующих manifests как Helm chart
- **Charts:** `helm/ratexai/` (main app), separate values per environment
- **Добавить:** bitnami/postgresql + bitnami/redis как subcharts
- **Values per env:** `values-dev.yaml`, `values-staging.yaml`, `values-prod.yaml`

### SCALE-002: RAG pipeline (pgvector)

- **Effort:** XL | **Deps:** FEAT-002 (file upload)
- **pgvector:** PostgreSQL extension — не нужна отдельная vector DB
- **Pipeline:** Upload → chunk (`RecursiveCharacterTextSplitter`) → embed → store → similarity search
- **Embedding:** OpenAI `text-embedding-3-small` (или local model)
- **Use cases:** Historical trade analyses, portfolio documentation, market research papers
- **Integration:** Agent context enrichment — top-k similar docs injected в prompt

### SCALE-003: Agent builder UI

- **Effort:** XL | **Deps:** FEAT-004 (RBAC), ARCH-002 (YAML config)
- **No-code создание** trading agent personas
- **Configure:** system prompt, available tools (MCP servers), model, temperature, credit cost
- **Preview:** test conversation перед публикацией
- **Publish:** to team catalog, marketplace-style

### SCALE-004: i18n

- **Effort:** L | **Deps:** none
- **Tech:** i18next + react-i18next
- **Languages:** English (default) + Russian (v1)
- **Backend:** Return error codes, frontend maps → translated strings
- **Dates/numbers:** Intl API для locale-aware formatting

### SCALE-005: Artifacts system

- **Effort:** XL | **Deps:** FE-002 (component architecture)
- **Tech:** CodeSandbox Sandpack library — sandboxed iframe
- **Supported:** React components, HTML, Mermaid diagrams
- **Self-hosted bundler:** `docker run -p 8080:80 ghcr.io/librechat-ai/codesandbox-client/bundler:latest`
- **CSP requirement:** `frame-src 'self' https://*.codesandbox.io` (или self-hosted domain)

---

## Dependency Graph

```
Phase 0 (Observability):
  OBS-001 ──→ OBS-003 (Sentry bridge needs Sentry)
  OBS-005 ──→ OBS-006 (Grafana needs Prometheus)
  OBS-001 + OBS-002 ──→ OBS-007 (Alerts need both Sentry projects)

Phase 1 (Security):
  SEC-001 + SEC-002 ──→ ARCH-003 (Middleware extraction after rate limits + headers exist)
  SEC-003 ──→ SEC-004 (Secrets management needs prod compose)

Phase 2 (Chat Persistence — CORE BUG FIX):
  DB-001 ──→ DB-002 (Schema must exist before wiring persistence)
  DB-001 ──→ DB-004 (Schema must exist before LLM logging)
  DB-002 ──→ DB-003 (Persistence must work before history API)
  DB-002 ──→ DB-005 (Message persistence before snapshot linking)

Phase 3-4 (Architecture):
  ARCH-002 ──→ MCP-002 (Protocol refactor uses YAML config)
  ARCH-006 ──→ ARCH-005 (Delta buffer needs Redis adapter for multi-instance)
  ARCH-004 already covered by DB-001 (conversation tree in new schema)

Phase 4b (Data Pipeline):
  DATA-001 ──→ DATA-002 (Summary tables before TA tables)
  DATA-001 + DATA-002 ──→ DATA-004 (Tables must exist before MCP reads from them)
  DB-005 + DATA-001 ──→ DATA-005 (Snapshots + summaries before context assembly)
  DATA-003 independent (Kafka schemas — infra prep)

Phase 5 (MCP):
  MCP-002 ──→ MCP-001 (Wallet uses protocol abstraction)
  MCP-002 ──→ MCP-004 (Per-user uses protocol abstraction)

Phase 6 (Frontend):
  FE-001 ──→ FE-002 (State migration before component restructure)
  ARCH-001 ──→ FE-002 (Shared types before component scaling)
  DB-003 ──→ FE-001 (History API before state management migration — enables React Query)

Phase 7-8 (Post-prod + Scale):
  FEAT-004 ──→ FEAT-001 (RBAC before admin dashboard)
  FEAT-003 ──→ FEAT-007 (LLM abstraction before per-model pricing)
  ARCH-004 ──→ FEAT-005 (Tree model before search)
  FEAT-002 ──→ SCALE-002 (File upload before RAG)
  FEAT-004 + ARCH-002 ──→ SCALE-003 (RBAC + YAML before agent builder)
  FE-002 ──→ SCALE-005 (Component architecture before artifacts)
```

## Timeline Overview

```
         Week 1   2   3   4   5   6   7   8   9  10  11  12  13  14
Phase 0  ████████████                                                 Observability
Phase 1       ██████████                                              Security
Phase 2    ██████████████                                             Chat Persistence ⚠️ P0
Phase 3              ██████████                                       Types & Config
Phase 4                   ████████████                                Data & Streaming
Phase 4b                       ██████████████                         Data Pipeline
Phase 5                             ██████████████                    MCP & Integrations
Phase 6                                       ████████████            Frontend Architecture
Phase 7  ────────────────── POST-PROD ──────────────────────────────  Features
Phase 8  ────────────────── 3-6 MONTHS ─────────────────────────────  Scale
```

---

## Total Task Count

| Phase | P0 | P1 | P2 | P3 | Total |
|---|---|---|---|---|---|
| 0: Observability | 4 | 3 | — | — | 7 |
| 1: Security | 3 | 2 | — | — | 5 |
| **2: Chat Persistence** | **5** | — | — | — | **5** |
| 3: Types & Config | — | 3 | — | — | 3 |
| 4: Data & Streaming | — | 5 | — | — | 5 |
| 4b: Data Pipeline | — | 2 | 3 | — | 5 |
| 5: MCP | — | 2 | 2 | — | 4 |
| 6: Frontend | — | 2 | 2 | — | 4 |
| 7: Post-prod | — | — | 7 | — | 7 |
| 8: Scale | — | — | — | 5 | 5 |
| **Total** | **12** | **19** | **14** | **5** | **50** |

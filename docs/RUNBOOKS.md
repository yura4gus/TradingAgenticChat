# Operational Runbooks

Quick-reference procedures for common RateXAI Trading Chat operations.

---

## 1. Deployment

### Deploy to Staging

```bash
# Push to main triggers auto-deploy to staging
git push origin main

# Verify staging health
curl https://staging.ratexai.io/health
curl https://staging.ratexai.io/health/ready
```

### Promote Staging to Production

1. Verify staging smoke tests pass in CI/CD pipeline
2. Trigger the manual "deploy-production" job in GitLab
3. Monitor `/health/ready` on production

### Rollback Production

```bash
# Re-tag the previous known-good image
docker pull registry.ratexai.io/ratexai-chat:<previous-sha>
docker tag registry.ratexai.io/ratexai-chat:<previous-sha> registry.ratexai.io/ratexai-chat:latest
docker push registry.ratexai.io/ratexai-chat:latest

# If using Kubernetes/ArgoCD, it will pick up the new tag automatically
# Otherwise restart the service manually
```

---

## 2. Monitoring & Health

### Check Application Health

```bash
# Liveness (fast, always returns 200 if process is running)
curl http://localhost:8000/health

# Readiness (deep check: Redis, MCP, LLM)
curl http://localhost:8000/health/ready
```

**Expected readiness response:**
```json
{"status": "ready", "checks": {"redis": "ok", "mcp": "ok", "llm": "ok (Claude)"}}
```

**Degraded response (503):**
```json
{"status": "degraded", "checks": {"redis": "error: Connection refused", ...}}
```

### Check Active Sessions

```bash
# Redis: count active sessions
redis-cli KEYS "chat:ctx:*" | wc -l

# Redis: list all profiles
redis-cli KEYS "chat:profile:*"
```

### Check Rate Limiting

```bash
# View rate limit entries for a user
redis-cli ZRANGE "chat:rate:<user_id>" 0 -1 WITHSCORES
```

---

## 3. Database Operations

### Check PostgreSQL Connection

```bash
# If POSTGRES_URL is set, verify connection
python -c "
import asyncio
from chat.database import get_database
async def check():
    db = await get_database()
    print('DB connected' if db else 'DB not configured')
asyncio.run(check())
"
```

### DB Outage Degradation Policy

When PostgreSQL is unavailable or `DATABASE_URL` is unset, chat must stay available in degraded mode.

- Connect/auth still succeeds (identity bootstrap falls back to non-persistent session context).
- Message processing continues, but v2 persistence and history hydration return empty results.
- Do not block user message flow on DB errors; log and emit degraded alerts from `/health/ready`.
- Recovery action: restore DB connectivity, then verify new writes appear in `/api/messages/{conversation_id}`.

Quick verification:

```bash
curl http://localhost:8000/health/ready
curl http://localhost:8000/metrics | grep -E "db_write_|db_read_history_ms"
```

### Reset User Profile

```bash
# Via Redis
redis-cli DEL "chat:profile:<user_id>"

# Via the chat — user can type "reset profile"
```

---

## 4. LLM Provider

### Switch LLM Provider

```bash
# Set in environment (restart required)
export LLM_PROVIDER=claude    # Claude (requires ANTHROPIC_API_KEY)
export LLM_PROVIDER=qwen      # Qwen (requires QWEN_BASE_URL)
export LLM_PROVIDER=demo      # Demo mode (no API keys needed)
export LLM_PROVIDER=auto      # Auto: tries Claude → Qwen → Demo
```

### Verify LLM Availability

```bash
curl http://localhost:8000/health/ready | jq '.checks.llm'
```

---

## 5. Redis Operations

### Flush Ephemeral Data

```bash
# Remove all session contexts (preserves profiles)
redis-cli KEYS "chat:ctx:*" | xargs redis-cli DEL

# Remove all rate limit entries
redis-cli KEYS "chat:rate:*" | xargs redis-cli DEL

# Remove all locks
redis-cli KEYS "chat:lock:*" | xargs redis-cli DEL
```

### Check Distributed Locks

```bash
# List active locks
redis-cli KEYS "chat:lock:*"

# Force-release a stuck lock
redis-cli DEL "chat:lock:<key>"
```

---

## 6. Feature Flags

### Toggle a Feature Flag

```bash
# Via environment variable (requires restart)
export FF_LIVE_EXECUTION=true

# Via Redis (instant, no restart)
redis-cli SET "ff:live_execution" "1"
redis-cli SET "ff:live_execution" "0"  # disable
```

### List All Flags

```bash
redis-cli KEYS "ff:*"
```

**Known flags:**
| Flag | Default | Description |
|------|---------|-------------|
| `live_execution` | false | Enable real trade execution |
| `jinja2_widgets` | false | Use Jinja2 widget templates |
| `llm_queue` | false | Route LLM calls through task queue |
| `detailed_cost_breakdown` | true | Show cost details in request records |
| `process_flow_v2` | true | Use V2 process flow UI |
| `whale_alerts` | false | Enable whale activity alerts |
| `debug_state_events` | false | Log all state events to console |

---

## 7. Troubleshooting

### "Session not ready" Error

**Cause:** Client sent a message before `connection_successful` completed.

**Fix:** Ensure the frontend sends `connection_successful` after receiving the Socket.IO `connect` event.

### High Memory Usage

**Cause:** In-memory backend accumulating sessions without cleanup.

**Fix:**
1. Switch to Redis backend: `export REDIS_URL=redis://localhost:6379`
2. Or restart the server to clear in-memory state

### Slow LLM Responses

**Cause:** LLM provider under load or network issues.

**Steps:**
1. Check `/health/ready` for LLM status
2. Verify API key is valid: `echo $ANTHROPIC_API_KEY | head -c 10`
3. Switch to demo mode temporarily: `export LLM_PROVIDER=demo`
4. Check task queue stats if queue is enabled

### WebSocket Connection Drops

**Cause:** Proxy timeout, network issues, or server restart.

**Steps:**
1. Check server logs for `session_end` events
2. Verify CORS settings include the frontend origin
3. Check proxy timeout settings (should be > 60s for WebSocket)

---

## 8. Avro Streaming Ops

### Validate Avro Contracts

```bash
make contracts-check
```

### Streaming Metrics Endpoint

```bash
curl http://localhost:8000/metrics
```

Key counters:

- `avro_publish_success_total`
- `avro_publish_failure_total`
- `avro_publish_retry_total`
- `avro_dlq_published_total`
- `avro_publish_delivery_failed_total`
- `db_write_message_ok`
- `db_write_message_fail`
- `db_write_request_ok`
- `db_write_request_fail`

History read latency gauge:

- `db_read_history_ms{endpoint="chat|conversation"}`

Prometheus alert rule examples:

- `docs/STREAMING_ALERTS_PROMQL.md`
- `docs/STREAMING_DASHBOARD_QUERIES.md`

Pre-release gate checklist:

- `docs/STREAMING_RELEASE_READINESS_CHECKLIST.md`

### Check Schema Registry Compatibility

```bash
export SCHEMA_REGISTRY_URL=http://localhost:8081
make contracts-compat
```

### Replay DLQ Records

```bash
export KAFKA_BOOTSTRAP_SERVERS=localhost:9092
export AVRO_DLQ_TOPIC=chat.events.dlq

# Preview only
export AVRO_DLQ_REPLAY_DRY_RUN=true
make dlq-replay

# Actual replay
export AVRO_DLQ_REPLAY_DRY_RUN=false
make dlq-replay
```

### Spark Late-Arrival Settings

```bash
export SPARK_LATE_ARRIVAL_SECONDS=3600
export SPARK_WATERMARK_SECONDS=7200
```

Late events are written to `lakehouse.analytics.chat_events_late`,
while on-time events go to `lakehouse.analytics.chat_events_raw`.

Spark decode failures are printed as a Prometheus-style line:

`spark_avro_decode_failure_total <count>`

---

## 8. Development

### Run Tests Locally

```bash
# Full suite
python -m pytest tests/ -q

# Skip known issues
python -m pytest tests/ --ignore=tests/integration/test_service_handlers.py -q

# With coverage
python -m pytest tests/ --cov --cov-report=html
open htmlcov/index.html
```

### Run Load Tests

```bash
pip install locust
locust -f tests/load/locustfile.py --host http://localhost:8000
# Open http://localhost:8089
```

### Check Type Safety

```bash
pip install mypy types-redis
mypy --config-file pyproject.toml chat/ agents/ models/
```

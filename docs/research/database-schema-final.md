# RateXAI Database Schema — Final Specification

> **Date:** 2026-03-12 | **Version:** 3.0 — Platform-grade schema
> **Supersedes:** `database-architecture-design.md` (v2, data pipeline layer)
> **Context:** Universal financial AI platform — chat, agents, wallet, DeFi, portfolio, execution, multimodal

---

## Architecture Principle

**Postgres = control plane + transactional app database + durable state layer.**

Postgres does NOT store:
- Full market data history, raw OHLCV archives
- Full on-chain transaction history, holder history
- Full social streams, raw news feeds
- Heavy embeddings corpora, large feature matrices
- Raw execution event logs at scale

Those live in **Iceberg + Spark + S3 + Kafka/Kafka Connect + serving layer**.

Postgres stores:
- Chat threads, messages, message parts
- Request records, process steps, pipeline summaries
- LLM transactions, tool calls
- Agent configs, identities, runs, schedules
- Widget metadata, attachment refs
- User state, wallet links, permissions
- Tags, topics, audit trail
- Search/filter/navigation metadata
- Refs, snapshots, summaries, small caches, links to analytical sources

---

## Four-Layer Separation

```
A. OLTP (Postgres)
   Users, threads, messages, request records, LLM transactions,
   agent configs, chat state, permissions, tags, widget refs,
   attachment refs, alert rules, lightweight caches, audit.

B. Analytical/Historical (Iceberg + Spark + S3)
   Large historical data, market arrays, on-chain, social,
   news, derived tables, feature tables, materialized research.

C. Streaming/Event (Kafka + Kafka Connect)
   Execution events, market updates, workflow events,
   financial events, real-time pipelines.

D. Serving Layer (Redis + PostgreSQL views)
   Normalized data for LLM/app: aggregates, enriched snapshots,
   feature payloads, wallet state, digest payloads, agent inputs,
   widget-ready data.
```

---

## Scope Model (Critical)

Every entity must be scoped. No ambiguous ownership.

```
thread_id     — which chat thread
message_id    — which message
request_id    — which request run
actor_id      — who (user/agent/system)
asset         — optional asset context
agent_id      — optional agent context
session_id    — browser/socket session (ephemeral)
run_id        — agent run instance
```

**Session ≠ Thread ≠ Request ≠ Asset context ≠ Agent context.**

---

## Actor/Identity Model

Multi-actor system from day one:

```
actor_type: "user" | "assistant" | "agent" | "system"
actor_id:   references users.id or agents.id or "system"
```

Supports: user↔assistant, user↔agent, agent↔agent, future user↔user.

---

## Priority Groups

| Group | Priority | Tables | Purpose |
|---|---|---|---|
| **P0-Core** | Before prod | 12 tables | Chat, messages, persistence, LLM logging |
| **P0-Request** | Before prod | 4 tables | Request tracking, process steps, tool calls |
| **P0-Ops** | Before prod | 2 tables | Audit, state transitions |
| **P1-Agent** | Sprint after prod | 10 tables | Agent system, configs, runs, schedules |
| **P1-Media** | Sprint after prod | 3 tables | Attachments, audio, multimodal |
| **P1-Metadata** | Sprint after prod | 4 tables | Tags, topics, entity links |
| **P1-Wallet** | Sprint after prod | 5 tables | Wallet, execution, portfolio refs |
| **P2-Search** | Post-prod | FTS indexes | Full-text search layer |

---

## P0-Core: Chat & Persistence (12 tables)

### users

```sql
CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_id     TEXT UNIQUE,                -- Legacy RateXAI user ID
    email           TEXT,
    display_name    TEXT DEFAULT '',
    avatar_url      TEXT DEFAULT '',
    role            TEXT DEFAULT 'user',         -- user, admin, service
    tier            TEXT DEFAULT 'free',         -- free, premium, enterprise
    preferences     JSONB DEFAULT '{}',         -- UI prefs, language, timezone
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ                  -- soft delete
);

CREATE UNIQUE INDEX idx_users_external ON users(external_id) WHERE external_id IS NOT NULL;
```

### chat_threads

```sql
CREATE TABLE chat_threads (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id        UUID NOT NULL REFERENCES users(id),
    workspace_id    UUID,                        -- future: org/workspace

    -- Identity
    title           TEXT DEFAULT 'New Chat',
    description     TEXT DEFAULT '',
    title_source    TEXT DEFAULT 'auto',         -- manual, auto, system, agent
    description_source TEXT DEFAULT 'system',    -- manual, system, agent
    title_updated_at   TIMESTAMPTZ,
    description_updated_at TIMESTAMPTZ,

    -- Type & status
    thread_type     TEXT DEFAULT 'direct',       -- direct, asset, research, agent,
                                                 -- shared, group, system, execution, alert
    status          TEXT DEFAULT 'active',        -- active, archived, closed, pinned

    -- Defaults
    default_asset       TEXT DEFAULT '',          -- BTC, ETH, etc.
    default_provider    TEXT DEFAULT '',          -- anthropic, openai, qwen
    default_model       TEXT DEFAULT '',          -- claude-sonnet-4-20250514
    default_agent_id    UUID,                    -- default agent for this thread

    -- Embedding context (Legacy RateXAI integration)
    parent_app      TEXT DEFAULT 'chat',          -- chat, wallet, defi, portfolio, execution
    external_ref    TEXT,                         -- reference ID from legacy system

    -- Settings
    system_context  TEXT DEFAULT '',              -- pinned system prompt for this thread
    visibility      TEXT DEFAULT 'private',       -- private, shared, public
    is_pinned       BOOLEAN DEFAULT FALSE,

    -- Flexible
    tags            TEXT[] DEFAULT '{}',
    metadata        JSONB DEFAULT '{}',           -- routing_mode, fallback_model, tool_profile, etc.

    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ                   -- soft delete
);

CREATE INDEX idx_threads_owner ON chat_threads(owner_id, updated_at DESC)
    WHERE deleted_at IS NULL;
CREATE INDEX idx_threads_type ON chat_threads(thread_type, owner_id)
    WHERE deleted_at IS NULL;
CREATE INDEX idx_threads_asset ON chat_threads(default_asset, owner_id)
    WHERE deleted_at IS NULL AND default_asset != '';
CREATE INDEX idx_threads_parent_app ON chat_threads(parent_app, owner_id)
    WHERE deleted_at IS NULL;
```

### thread_participants

```sql
CREATE TABLE thread_participants (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    thread_id       UUID NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
    actor_type      TEXT NOT NULL,                -- user, agent, system
    actor_id        UUID NOT NULL,                -- references users.id or agents.id
    role            TEXT DEFAULT 'member',         -- owner, member, observer, agent
    joined_at       TIMESTAMPTZ DEFAULT NOW(),
    left_at         TIMESTAMPTZ,
    metadata        JSONB DEFAULT '{}',

    UNIQUE(thread_id, actor_type, actor_id)
);

CREATE INDEX idx_participants_thread ON thread_participants(thread_id)
    WHERE left_at IS NULL;
CREATE INDEX idx_participants_actor ON thread_participants(actor_type, actor_id);
```

### chat_messages

```sql
CREATE TABLE chat_messages (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id          TEXT UNIQUE NOT NULL,          -- client-generated (idempotency key)
    thread_id           UUID NOT NULL REFERENCES chat_threads(id),
    parent_message_id   TEXT,                          -- for branching/edit/regenerate

    -- Actor (who sent this)
    sender_type         TEXT NOT NULL,                  -- user, assistant, system, agent
    sender_id           UUID,                          -- references users.id or agents.id
    role                TEXT NOT NULL,                  -- user, assistant, system, tool

    -- Content
    message_type        TEXT DEFAULT 'text',            -- text, audio, image, file, widget,
                                                       -- system, artifact, action, tool_result,
                                                       -- structured_response
    text_content        TEXT DEFAULT '',                -- plain text (primary searchable content)

    -- Provider info (for assistant messages)
    provider            TEXT DEFAULT '',                -- anthropic, qwen, openai, demo
    model               TEXT DEFAULT '',                -- claude-sonnet-4-20250514, qwen3:8b

    -- Lifecycle
    status              TEXT DEFAULT 'created',         -- created, streaming, complete, error,
                                                        -- cancelled, partial
    unfinished          BOOLEAN DEFAULT FALSE,          -- true during streaming
    error               BOOLEAN DEFAULT FALSE,
    error_message       TEXT DEFAULT '',
    finish_reason       TEXT DEFAULT '',                -- stop, max_tokens, tool_use

    -- Token accounting (per message)
    token_count         INTEGER DEFAULT 0,
    prompt_tokens       INTEGER DEFAULT 0,
    completion_tokens   INTEGER DEFAULT 0,

    -- Financial context
    asset_symbol        TEXT DEFAULT '',
    asset_price_at      NUMERIC(18,8),                 -- price when message was created
    snapshot_id         UUID,                           -- ref to context_snapshot

    -- Anchoring
    request_id          TEXT DEFAULT '',                -- which request produced this
    run_id              TEXT DEFAULT '',                -- which agent run

    -- Flexible metadata
    metadata            JSONB DEFAULT '{}',             -- {command, widgets_built, cost_breakdown,
                                                        --  source_tracker, routing_mode, etc.}

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_messages_thread ON chat_messages(thread_id, created_at);
CREATE INDEX idx_messages_sender ON chat_messages(sender_type, sender_id, created_at DESC);
CREATE INDEX idx_messages_message_id ON chat_messages(message_id);
CREATE INDEX idx_messages_parent ON chat_messages(parent_message_id)
    WHERE parent_message_id IS NOT NULL;
CREATE INDEX idx_messages_status ON chat_messages(status) WHERE status != 'complete';
CREATE INDEX idx_messages_request ON chat_messages(request_id) WHERE request_id != '';
CREATE INDEX idx_messages_asset ON chat_messages(asset_symbol) WHERE asset_symbol != '';
```

### message_parts

```sql
CREATE TABLE message_parts (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id      UUID NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
    thread_id       UUID NOT NULL,                    -- denormalized for query efficiency

    -- Part identity
    part_index      INTEGER NOT NULL DEFAULT 0,        -- render order within message
    part_type       TEXT NOT NULL,                      -- text, widget, image, audio, file,
                                                        -- code, table, citation, action,
                                                        -- tool_call, tool_result, artifact

    -- Content (exactly one of these populated based on part_type)
    text_content    TEXT,                               -- for text parts
    widget_id       UUID,                              -- ref to widgets table
    attachment_id   UUID,                              -- ref to attachments table
    audio_id        UUID,                              -- ref to audio_assets table

    -- Structured content (for tool_call, action, code, table, citation, artifact)
    structured      JSONB DEFAULT '{}',                -- type-specific payload
                                                        -- tool_call: {tool_name, arguments, call_id}
                                                        -- tool_result: {call_id, output, is_error}
                                                        -- code: {language, source, filename}
                                                        -- table: {headers, rows}
                                                        -- citation: {source, url, excerpt}
                                                        -- action: {action_type, label, payload}
                                                        -- artifact: {artifact_type, title, content}

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_parts_message ON message_parts(message_id, part_index);
CREATE INDEX idx_parts_thread ON message_parts(thread_id);
CREATE INDEX idx_parts_widget ON message_parts(widget_id) WHERE widget_id IS NOT NULL;
```

### widgets

```sql
CREATE TABLE widgets (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    widget_type     TEXT NOT NULL,                      -- QUICK_STATS, MARKET_MOOD, LEVELS,
                                                        -- INDICATORS, FLOW_PRESSURE, WHALE_TRACKER,
                                                        -- SETUP, CONFIRM, NARRATIVE_PULSE,
                                                        -- PORTFOLIO_ANALYSIS, BTC_ANALYSIS, etc.

    -- Scope (strict — no cross-chat bleed)
    thread_id       UUID NOT NULL REFERENCES chat_threads(id),
    message_id      UUID,                              -- which message contains this widget
    request_id      TEXT DEFAULT '',                    -- which request produced it
    asset           TEXT DEFAULT '',                    -- asset context

    -- Payload
    payload         JSONB NOT NULL DEFAULT '{}',       -- full widget data (typed per widget_type)
    payload_schema_version TEXT DEFAULT '1.0',         -- for schema evolution

    -- State
    status          TEXT DEFAULT 'active',              -- active, expired, error
    render_order    INTEGER DEFAULT 0,                  -- within message

    -- Source provenance
    data_source     TEXT DEFAULT '',                    -- mcp, binance, llm, demo
    data_freshness  TEXT DEFAULT '',                    -- realtime, near_rt, batch, unknown
    confidence      INTEGER DEFAULT 0,                  -- 0-100

    -- Refs to analytical sources
    source_refs     JSONB DEFAULT '[]',                -- [{provider, source_type, freshness, latency_ms}]

    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_widgets_thread ON widgets(thread_id);
CREATE INDEX idx_widgets_message ON widgets(message_id) WHERE message_id IS NOT NULL;
CREATE INDEX idx_widgets_type ON widgets(widget_type);
CREATE INDEX idx_widgets_asset ON widgets(asset) WHERE asset != '';
```

### llm_transactions

```sql
CREATE TABLE llm_transactions (
    id                  BIGSERIAL PRIMARY KEY,

    -- Actor
    user_id             UUID REFERENCES users(id),
    agent_id            UUID,                          -- if agent-initiated

    -- Scope
    thread_id           UUID REFERENCES chat_threads(id),
    message_id          TEXT DEFAULT '',                -- ref to response message
    request_id          TEXT DEFAULT '',
    run_id              TEXT DEFAULT '',                -- agent run

    -- Provider (provider-agnostic design)
    provider            TEXT NOT NULL,                  -- anthropic, openai, qwen, deepseek, local, router
    model               TEXT NOT NULL,
    endpoint            TEXT DEFAULT '',                -- anonymized API endpoint

    -- Token accounting (detailed)
    prompt_tokens       INTEGER DEFAULT 0,
    completion_tokens   INTEGER DEFAULT 0,
    total_tokens        INTEGER DEFAULT 0,
    cache_read_tokens   INTEGER DEFAULT 0,             -- Anthropic prompt caching
    cache_write_tokens  INTEGER DEFAULT 0,
    reasoning_tokens    INTEGER DEFAULT 0,             -- o1/thinking tokens

    -- Cost
    raw_cost            NUMERIC(12,8) DEFAULT 0,       -- actual $ cost estimate
    cost_actual         NUMERIC(12,8),                 -- actual cost if different from estimate
    credits_charged     INTEGER DEFAULT 0,              -- internal credits
    billing_unit        TEXT DEFAULT 'token',           -- token, request, minute
    currency            TEXT DEFAULT 'USD',

    -- Pricing snapshot (at time of request)
    pricing_snapshot    JSONB DEFAULT '{}',             -- {input_per_1k, output_per_1k, cache_per_1k}

    -- Performance
    latency_ms          INTEGER DEFAULT 0,
    time_to_first_token_ms INTEGER DEFAULT 0,           -- streaming TTFT

    -- Context
    context_type        TEXT DEFAULT 'message',         -- message, title_gen, summary,
                                                        -- process_update, widget_data,
                                                        -- tool_augmented, agent_run, background
    status              TEXT DEFAULT 'ok',              -- ok, error, cancelled, timeout
    finish_reason       TEXT DEFAULT '',
    error_message       TEXT DEFAULT '',

    -- Routing
    routing_mode        TEXT DEFAULT 'direct',          -- direct, fallback, router
    fallback_model      TEXT DEFAULT '',                -- if fallback was used
    tool_profile        TEXT DEFAULT '',                -- which tools were available
    reasoning_profile   TEXT DEFAULT '',                -- thinking mode if any

    -- Flexible
    metadata            JSONB DEFAULT '{}',             -- {temperature, max_tokens, tools_used,
                                                        --  system_prompt_hash, etc.}

    created_at          TIMESTAMPTZ DEFAULT NOW()
);

-- Append-only: NO UPDATE, NO DELETE
CREATE INDEX idx_llm_tx_user ON llm_transactions(user_id, created_at DESC);
CREATE INDEX idx_llm_tx_thread ON llm_transactions(thread_id) WHERE thread_id IS NOT NULL;
CREATE INDEX idx_llm_tx_provider ON llm_transactions(provider, created_at DESC);
CREATE INDEX idx_llm_tx_model ON llm_transactions(model, created_at DESC);
CREATE INDEX idx_llm_tx_context ON llm_transactions(context_type, created_at DESC);
CREATE INDEX idx_llm_tx_agent ON llm_transactions(agent_id) WHERE agent_id IS NOT NULL;
```

### context_snapshots

```sql
CREATE TABLE context_snapshots (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID REFERENCES users(id),
    thread_id       UUID REFERENCES chat_threads(id),
    asset           TEXT NOT NULL,

    -- Market state
    price           NUMERIC(18,8),
    technical       JSONB DEFAULT '{}',                -- {indicators, levels, ohlcv_summary}
    onchain         JSONB DEFAULT '{}',                -- {quick_stats, whale_flows, creator_info}
    sentiment       JSONB DEFAULT '{}',                -- {fear_greed, social, funding_rate}

    -- Portfolio state
    portfolio       JSONB DEFAULT '{}',                -- {holdings, total_value, cash_position}
    positions       JSONB DEFAULT '[]',                -- open positions at this moment

    -- Feature bundles (structured payload refs)
    feature_bundle  JSONB DEFAULT '{}',                -- aggregated features from serving layer
    bundle_version  TEXT DEFAULT '1.0',                -- schema version for feature bundle

    -- Sources used
    sources         JSONB DEFAULT '[]',                -- [{provider, source_type, freshness, latency_ms}]
    data_mode       TEXT DEFAULT 'unknown',             -- live, demo, mixed

    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_snapshot_user_asset ON context_snapshots(user_id, asset, created_at DESC);
CREATE INDEX idx_snapshot_thread ON context_snapshots(thread_id, created_at DESC);
```

### chat_credits

```sql
-- Already exists. Keep as-is with minor extensions.
CREATE TABLE chat_credits (
    user_id         UUID PRIMARY KEY REFERENCES users(id),
    balance         INTEGER DEFAULT 0,
    tier            TEXT DEFAULT 'free',                -- free, premium, enterprise
    deposit         INTEGER DEFAULT 0,
    daily_limit     INTEGER DEFAULT 100,
    daily_used      INTEGER DEFAULT 0,
    daily_reset_at  TIMESTAMPTZ,
    subscription_level TEXT DEFAULT 'free',
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);
```

### chat_credit_ledger

```sql
-- Already exists and working correctly. Append-only.
CREATE TABLE chat_credit_ledger (
    id              BIGSERIAL PRIMARY KEY,
    user_id         UUID NOT NULL REFERENCES users(id),
    amount          INTEGER NOT NULL,                   -- positive=credit, negative=debit
    balance_after   INTEGER NOT NULL,
    reason          TEXT NOT NULL,                       -- charge, refund, deposit, bonus, daily_reset
    thread_id       UUID,
    request_id      TEXT DEFAULT '',
    provider        TEXT DEFAULT '',
    model           TEXT DEFAULT '',
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Append-only: NO UPDATE, NO DELETE
CREATE INDEX idx_ledger_user ON chat_credit_ledger(user_id, created_at DESC);
```

### chat_profiles

```sql
-- Already exists. Keep as-is.
CREATE TABLE chat_profiles (
    user_id         UUID PRIMARY KEY REFERENCES users(id),
    profile_json    JSONB DEFAULT '{}'                  -- risk tolerance, trading style, preferences
);
```

---

## P0-Request: Request Tracking (4 tables)

### request_records

```sql
CREATE TABLE request_records (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id      TEXT UNIQUE NOT NULL,

    -- Scope
    thread_id       UUID NOT NULL REFERENCES chat_threads(id),
    user_id         UUID NOT NULL REFERENCES users(id),
    message_id      TEXT,                              -- anchor message
    agent_id        UUID,                              -- which agent handled

    -- Input
    input_text      TEXT DEFAULT '',                    -- user's original input
    command         TEXT DEFAULT '',                    -- parsed command (e.g., /analyze)
    asset           TEXT DEFAULT '',

    -- Outcome
    status          TEXT DEFAULT 'running',             -- running, complete, error, cancelled, timeout
    completion_state TEXT DEFAULT '',                   -- success, partial, no_data, fallback
    error_message   TEXT DEFAULT '',

    -- Metrics
    duration_ms     INTEGER DEFAULT 0,
    total_tokens    INTEGER DEFAULT 0,
    total_cost      NUMERIC(12,8) DEFAULT 0,
    credits_charged INTEGER DEFAULT 0,
    llm_calls       INTEGER DEFAULT 0,
    tool_calls      INTEGER DEFAULT 0,
    widgets_built   INTEGER DEFAULT 0,

    -- Sources used
    sources         JSONB DEFAULT '[]',                -- [{provider, tool, latency_ms, status}]
    snapshot_id     UUID,                              -- context snapshot used

    -- Flexible
    metadata        JSONB DEFAULT '{}',                -- {routing, persona, model, temperature, etc.}

    created_at      TIMESTAMPTZ DEFAULT NOW(),
    completed_at    TIMESTAMPTZ,
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_request_thread ON request_records(thread_id, created_at DESC);
CREATE INDEX idx_request_user ON request_records(user_id, created_at DESC);
CREATE INDEX idx_request_status ON request_records(status) WHERE status = 'running';
```

### request_process_steps

```sql
CREATE TABLE request_process_steps (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id      TEXT NOT NULL,                      -- FK to request_records.request_id
    thread_id       UUID NOT NULL,

    -- Step identity
    step_index      INTEGER NOT NULL DEFAULT 0,         -- order within request
    step_type       TEXT NOT NULL,                       -- thinking, tool_call, llm_call,
                                                         -- widget_build, data_fetch, summary,
                                                         -- process_update, error_recovery

    -- Content
    title           TEXT DEFAULT '',                     -- "Fetching technical data..."
    detail          TEXT DEFAULT '',                     -- longer description
    status          TEXT DEFAULT 'running',              -- running, complete, error, skipped
    duration_ms     INTEGER DEFAULT 0,

    -- Tool/source info
    tool_name       TEXT DEFAULT '',
    provider        TEXT DEFAULT '',
    source_type     TEXT DEFAULT '',

    -- Flexible
    metadata        JSONB DEFAULT '{}',                 -- step-specific data

    created_at      TIMESTAMPTZ DEFAULT NOW(),
    completed_at    TIMESTAMPTZ
);

CREATE INDEX idx_steps_request ON request_process_steps(request_id, step_index);
CREATE INDEX idx_steps_thread ON request_process_steps(thread_id);
```

### tool_calls

```sql
CREATE TABLE tool_calls (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id      TEXT NOT NULL,
    thread_id       UUID NOT NULL,
    message_id      TEXT DEFAULT '',
    agent_id        UUID,

    -- Tool identity
    tool_name       TEXT NOT NULL,                       -- get_technical_summary, wallet_balance, etc.
    tool_provider   TEXT DEFAULT '',                     -- mcp_technical, mcp_onchain, etc.
    mcp_server      TEXT DEFAULT '',                     -- which MCP server

    -- Execution
    arguments       JSONB DEFAULT '{}',                  -- input arguments
    result          JSONB DEFAULT '{}',                  -- output (truncated if large)
    result_size     INTEGER DEFAULT 0,                   -- bytes
    status          TEXT DEFAULT 'ok',                   -- ok, error, timeout, circuit_open
    error_message   TEXT DEFAULT '',
    latency_ms      INTEGER DEFAULT 0,

    -- Provenance
    data_freshness  TEXT DEFAULT '',                     -- realtime, near_rt, batch, cache
    cache_hit       BOOLEAN DEFAULT FALSE,

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_tool_calls_request ON tool_calls(request_id);
CREATE INDEX idx_tool_calls_thread ON tool_calls(thread_id, created_at DESC);
CREATE INDEX idx_tool_calls_tool ON tool_calls(tool_name, created_at DESC);
```

### pipeline_summaries

```sql
CREATE TABLE pipeline_summaries (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id      TEXT UNIQUE NOT NULL,
    thread_id       UUID NOT NULL,
    user_id         UUID NOT NULL,

    -- Summary of what happened
    input_summary   TEXT DEFAULT '',                     -- brief of user's ask
    output_summary  TEXT DEFAULT '',                     -- brief of result
    persona         TEXT DEFAULT '',                     -- which agent persona
    asset           TEXT DEFAULT '',

    -- Activity summary
    steps_count     INTEGER DEFAULT 0,
    tools_used      TEXT[] DEFAULT '{}',                 -- list of tool names
    widgets_types   TEXT[] DEFAULT '{}',                 -- list of widget types built
    sources_used    TEXT[] DEFAULT '{}',                 -- list of data sources

    -- Metrics
    total_duration_ms INTEGER DEFAULT 0,
    total_tokens    INTEGER DEFAULT 0,
    total_cost      NUMERIC(12,8) DEFAULT 0,

    -- State
    completion_state TEXT DEFAULT '',                    -- success, partial, error, fallback

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_pipeline_thread ON pipeline_summaries(thread_id, created_at DESC);
CREATE INDEX idx_pipeline_user ON pipeline_summaries(user_id, created_at DESC);
```

---

## P0-Ops: Audit & State (2 tables)

### audit_events

```sql
CREATE TABLE audit_events (
    id              BIGSERIAL PRIMARY KEY,
    event_type      TEXT NOT NULL,                       -- request.start, request.complete,
                                                         -- message.create, message.update,
                                                         -- tool.call, tool.result,
                                                         -- agent.run, agent.action,
                                                         -- wallet.connect, wallet.send,
                                                         -- config.change, permission.change,
                                                         -- widget.create, credit.charge

    -- Actor
    actor_type      TEXT NOT NULL,                       -- user, agent, system
    actor_id        UUID,

    -- Scope
    thread_id       UUID,
    message_id      TEXT,
    request_id      TEXT,
    agent_id        UUID,

    -- What happened
    target_type     TEXT DEFAULT '',                     -- message, thread, widget, wallet, config, etc.
    target_id       TEXT DEFAULT '',
    action          TEXT DEFAULT '',                     -- create, update, delete, execute, approve
    detail          TEXT DEFAULT '',                     -- human-readable description

    -- Context
    metadata        JSONB DEFAULT '{}',                  -- event-specific data
    ip_address      TEXT DEFAULT '',                     -- for security audit

    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Append-only: NO UPDATE, NO DELETE
-- Partitioned by month for performance
CREATE INDEX idx_audit_actor ON audit_events(actor_type, actor_id, created_at DESC);
CREATE INDEX idx_audit_thread ON audit_events(thread_id, created_at DESC) WHERE thread_id IS NOT NULL;
CREATE INDEX idx_audit_type ON audit_events(event_type, created_at DESC);
```

### state_transitions

```sql
CREATE TABLE state_transitions (
    id              BIGSERIAL PRIMARY KEY,
    entity_type     TEXT NOT NULL,                       -- message, request, thread, widget, agent_run
    entity_id       TEXT NOT NULL,
    from_state      TEXT NOT NULL,
    to_state        TEXT NOT NULL,
    reason          TEXT DEFAULT '',
    actor_type      TEXT DEFAULT 'system',
    actor_id        UUID,
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Append-only
CREATE INDEX idx_transitions_entity ON state_transitions(entity_type, entity_id, created_at);
```

---

## P1-Agent: Agent System (10 tables)

### agents

```sql
CREATE TABLE agents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id        UUID NOT NULL REFERENCES users(id),

    -- Identity
    name            TEXT NOT NULL,
    slug            TEXT UNIQUE,                         -- url-friendly identifier
    description     TEXT DEFAULT '',
    persona         TEXT DEFAULT '',                     -- personality description
    goal            TEXT DEFAULT '',                     -- agent's objective
    avatar_url      TEXT DEFAULT '',

    -- Capabilities
    capabilities    TEXT[] DEFAULT '{}',                  -- analysis, trading, monitoring, digest, alert
    instructions    TEXT DEFAULT '',                      -- custom instructions

    -- Model binding
    provider        TEXT DEFAULT '',
    model           TEXT DEFAULT '',
    temperature     NUMERIC(3,2) DEFAULT 0.3,
    max_tokens      INTEGER DEFAULT 4096,
    reasoning_profile TEXT DEFAULT '',                    -- thinking mode

    -- Access
    tool_access     TEXT[] DEFAULT '{}',                  -- which tools this agent can use
    source_access   TEXT[] DEFAULT '{}',                  -- which data sources
    wallet_permissions TEXT[] DEFAULT '{}',               -- read_balance, send (future)

    -- Interaction rules
    interaction_mode TEXT DEFAULT 'reactive',             -- reactive, proactive, scheduled, monitor
    can_create_threads BOOLEAN DEFAULT FALSE,
    can_send_alerts BOOLEAN DEFAULT FALSE,

    -- State
    status          TEXT DEFAULT 'active',                -- active, paused, draft, archived

    -- Credit config
    credit_cost     INTEGER DEFAULT 5,                    -- credits per invocation
    max_daily_runs  INTEGER DEFAULT 100,

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ
);

CREATE INDEX idx_agents_owner ON agents(owner_id) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX idx_agents_slug ON agents(slug) WHERE slug IS NOT NULL AND deleted_at IS NULL;
```

### agent_profiles

```sql
CREATE TABLE agent_profiles (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,

    -- Persona config
    system_prompt   TEXT DEFAULT '',                      -- full system prompt
    prompt_version  TEXT DEFAULT '1.0',
    risk_profile    TEXT DEFAULT 'moderate',              -- conservative, moderate, aggressive
    trading_style   TEXT DEFAULT '',                      -- scalper, day_trader, swing, institutional

    -- Context config
    context_window_tokens INTEGER DEFAULT 8192,
    include_portfolio BOOLEAN DEFAULT TRUE,
    include_onchain BOOLEAN DEFAULT TRUE,
    include_sentiment BOOLEAN DEFAULT TRUE,
    include_news    BOOLEAN DEFAULT TRUE,

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_agent_profiles_agent ON agent_profiles(agent_id);
```

### agent_configs

```sql
CREATE TABLE agent_configs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    config_key      TEXT NOT NULL,                        -- provider, model, temperature, etc.
    config_value    JSONB NOT NULL,
    version         INTEGER DEFAULT 1,
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(agent_id, config_key, version)
);

CREATE INDEX idx_agent_configs_agent ON agent_configs(agent_id) WHERE is_active = TRUE;
```

### agent_filters

```sql
CREATE TABLE agent_filters (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    filter_type     TEXT NOT NULL,                        -- asset, chain, topic, subtopic,
                                                          -- narrative, source, wallet_group,
                                                          -- risk_threshold, alert_threshold
    filter_value    TEXT NOT NULL,
    operator        TEXT DEFAULT 'include',               -- include, exclude, gte, lte, eq
    priority        INTEGER DEFAULT 0,
    is_active       BOOLEAN DEFAULT TRUE,
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_agent_filters_agent ON agent_filters(agent_id) WHERE is_active = TRUE;
CREATE INDEX idx_agent_filters_type ON agent_filters(filter_type, filter_value);
```

### agent_sources

```sql
CREATE TABLE agent_sources (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    source_type     TEXT NOT NULL,                        -- mcp_server, api, database, kafka_topic,
                                                          -- iceberg_table, serving_layer
    source_name     TEXT NOT NULL,                        -- technical, onchain, sentiment, etc.
    config          JSONB DEFAULT '{}',                   -- source-specific config
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_agent_sources_agent ON agent_sources(agent_id) WHERE is_active = TRUE;
```

### agent_runs

```sql
CREATE TABLE agent_runs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id          TEXT UNIQUE NOT NULL,
    agent_id        UUID NOT NULL REFERENCES agents(id),
    user_id         UUID REFERENCES users(id),           -- who triggered (null if scheduled)
    thread_id       UUID REFERENCES chat_threads(id),

    -- Trigger
    trigger_type    TEXT NOT NULL,                        -- user_request, schedule, alert,
                                                          -- monitor, agent_to_agent
    trigger_ref     TEXT DEFAULT '',                      -- reference to trigger source

    -- Execution
    status          TEXT DEFAULT 'running',               -- running, complete, error, cancelled, timeout
    started_at      TIMESTAMPTZ DEFAULT NOW(),
    completed_at    TIMESTAMPTZ,
    duration_ms     INTEGER DEFAULT 0,

    -- Results
    messages_created INTEGER DEFAULT 0,
    widgets_created INTEGER DEFAULT 0,
    tools_called    INTEGER DEFAULT 0,
    tokens_used     INTEGER DEFAULT 0,
    credits_charged INTEGER DEFAULT 0,

    -- Context
    input_summary   TEXT DEFAULT '',
    output_summary  TEXT DEFAULT '',
    asset           TEXT DEFAULT '',
    error_message   TEXT DEFAULT '',

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_agent_runs_agent ON agent_runs(agent_id, created_at DESC);
CREATE INDEX idx_agent_runs_user ON agent_runs(user_id, created_at DESC) WHERE user_id IS NOT NULL;
CREATE INDEX idx_agent_runs_status ON agent_runs(status) WHERE status = 'running';
```

### agent_schedules

```sql
CREATE TABLE agent_schedules (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    schedule_type   TEXT NOT NULL,                        -- cron, interval, event_trigger
    schedule_expr   TEXT NOT NULL,                        -- "0 */4 * * *" or "every 4h" or "on:price_alert"
    timezone        TEXT DEFAULT 'UTC',
    is_active       BOOLEAN DEFAULT TRUE,
    last_run_at     TIMESTAMPTZ,
    next_run_at     TIMESTAMPTZ,

    -- Delivery
    delivery_mode   TEXT DEFAULT 'thread',                -- thread, notification, digest, email
    delivery_thread_id UUID,                             -- target thread for output
    digest_mode     TEXT DEFAULT '',                      -- daily, weekly, on_change

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_schedules_agent ON agent_schedules(agent_id) WHERE is_active = TRUE;
CREATE INDEX idx_schedules_next ON agent_schedules(next_run_at) WHERE is_active = TRUE;
```

### agent_alert_rules

```sql
CREATE TABLE agent_alert_rules (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id),

    -- Rule definition
    rule_name       TEXT NOT NULL,
    rule_type       TEXT NOT NULL,                        -- price_cross, indicator_threshold,
                                                          -- pattern_detected, whale_movement,
                                                          -- news_keyword, portfolio_risk
    condition       JSONB NOT NULL,                       -- {asset, operator, value, timeframe}
    asset           TEXT DEFAULT '',
    severity        TEXT DEFAULT 'info',                   -- info, warning, critical

    -- Delivery
    delivery_mode   TEXT DEFAULT 'notification',           -- notification, thread, email
    delivery_thread_id UUID,
    cooldown_minutes INTEGER DEFAULT 60,                   -- min time between alerts
    max_daily       INTEGER DEFAULT 10,

    -- State
    is_active       BOOLEAN DEFAULT TRUE,
    last_triggered  TIMESTAMPTZ,
    trigger_count   INTEGER DEFAULT 0,

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_alerts_agent ON agent_alert_rules(agent_id) WHERE is_active = TRUE;
CREATE INDEX idx_alerts_user ON agent_alert_rules(user_id) WHERE is_active = TRUE;
CREATE INDEX idx_alerts_asset ON agent_alert_rules(asset) WHERE asset != '' AND is_active = TRUE;
```

### agent_messages

```sql
-- Agent-to-agent or agent-initiated messages that may not be in a user thread
CREATE TABLE agent_messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    from_agent_id   UUID NOT NULL REFERENCES agents(id),
    to_agent_id     UUID,                                -- null if to user
    to_user_id      UUID REFERENCES users(id),
    thread_id       UUID REFERENCES chat_threads(id),

    message_type    TEXT NOT NULL,                         -- alert, digest, report, handoff, query
    content         TEXT NOT NULL,
    structured      JSONB DEFAULT '{}',
    priority        TEXT DEFAULT 'normal',                 -- low, normal, high, urgent

    status          TEXT DEFAULT 'pending',                -- pending, delivered, read, expired
    delivered_at    TIMESTAMPTZ,
    read_at         TIMESTAMPTZ,

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_agent_msg_to_user ON agent_messages(to_user_id, created_at DESC) WHERE to_user_id IS NOT NULL;
CREATE INDEX idx_agent_msg_from ON agent_messages(from_agent_id, created_at DESC);
```

---

## P1-Media: Attachments & Audio (3 tables)

### attachments

```sql
CREATE TABLE attachments (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID REFERENCES users(id),
    thread_id       UUID REFERENCES chat_threads(id),
    message_id      UUID,

    -- File identity
    filename        TEXT NOT NULL,
    mime_type       TEXT NOT NULL,
    file_size       INTEGER NOT NULL,                     -- bytes
    checksum        TEXT DEFAULT '',                       -- SHA-256

    -- Storage (heavy binaries NOT in Postgres)
    storage_backend TEXT DEFAULT 'local',                  -- local, s3, gcs
    storage_uri     TEXT NOT NULL,                         -- s3://bucket/path or /uploads/...
    storage_region  TEXT DEFAULT '',

    -- Preview
    preview_uri     TEXT DEFAULT '',                       -- thumbnail/preview
    preview_type    TEXT DEFAULT '',

    -- Processing
    status          TEXT DEFAULT 'uploaded',               -- uploaded, processing, ready, error
    extracted_text  TEXT DEFAULT '',                       -- OCR / text extraction
    processing_metadata JSONB DEFAULT '{}',

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_attachments_thread ON attachments(thread_id) WHERE thread_id IS NOT NULL;
CREATE INDEX idx_attachments_user ON attachments(user_id);
```

### audio_assets

```sql
CREATE TABLE audio_assets (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID REFERENCES users(id),
    thread_id       UUID REFERENCES chat_threads(id),
    message_id      UUID,

    -- Audio identity
    direction       TEXT NOT NULL,                         -- input (user voice), output (TTS)
    duration_ms     INTEGER DEFAULT 0,
    language        TEXT DEFAULT '',
    mime_type       TEXT DEFAULT 'audio/webm',
    file_size       INTEGER DEFAULT 0,

    -- Storage
    storage_uri     TEXT NOT NULL,
    storage_backend TEXT DEFAULT 'local',

    -- Transcription
    transcript      TEXT DEFAULT '',
    translation     TEXT DEFAULT '',                       -- if source language != target
    stt_provider    TEXT DEFAULT '',                       -- whisper, deepgram, etc.
    stt_metadata    JSONB DEFAULT '{}',                   -- {confidence, segments, etc.}

    -- TTS (for output)
    tts_provider    TEXT DEFAULT '',
    tts_voice       TEXT DEFAULT '',
    tts_metadata    JSONB DEFAULT '{}',

    -- State
    status          TEXT DEFAULT 'uploaded',               -- uploaded, transcribing, ready, error

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_audio_thread ON audio_assets(thread_id) WHERE thread_id IS NOT NULL;
CREATE INDEX idx_audio_message ON audio_assets(message_id) WHERE message_id IS NOT NULL;
```

### artifacts

```sql
CREATE TABLE artifacts (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    thread_id       UUID REFERENCES chat_threads(id),
    message_id      UUID,
    request_id      TEXT DEFAULT '',

    -- Artifact identity
    artifact_type   TEXT NOT NULL,                         -- code, chart, report, table, diagram, html
    title           TEXT DEFAULT '',
    language        TEXT DEFAULT '',                       -- for code artifacts
    filename        TEXT DEFAULT '',

    -- Content
    content         TEXT DEFAULT '',                       -- source code, markdown, HTML
    content_hash    TEXT DEFAULT '',                       -- for dedup

    -- Execution (for code artifacts)
    is_executable   BOOLEAN DEFAULT FALSE,
    sandbox_url     TEXT DEFAULT '',                       -- CodeSandbox/Sandpack URL

    -- Versioning
    version         INTEGER DEFAULT 1,
    parent_id       UUID,                                  -- previous version

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_artifacts_thread ON artifacts(thread_id) WHERE thread_id IS NOT NULL;
CREATE INDEX idx_artifacts_type ON artifacts(artifact_type);
```

---

## P1-Metadata: Tags & Topics (4 tables)

### tag_registry

```sql
CREATE TABLE tag_registry (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT UNIQUE NOT NULL,
    tag_type        TEXT DEFAULT 'general',               -- general, strategy, risk, source,
                                                          -- entity, asset, auto
    description     TEXT DEFAULT '',
    color           TEXT DEFAULT '',                       -- hex color for UI
    created_by      UUID,
    is_system       BOOLEAN DEFAULT FALSE,
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_tags_name ON tag_registry(name);
```

### topic_registry

```sql
CREATE TABLE topic_registry (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    parent_id       UUID REFERENCES topic_registry(id),   -- subtopics
    topic_type      TEXT DEFAULT 'general',                -- general, narrative, strategy, risk
    description     TEXT DEFAULT '',
    is_system       BOOLEAN DEFAULT FALSE,
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(name, parent_id)
);

CREATE INDEX idx_topics_parent ON topic_registry(parent_id);
```

### entity_tags

```sql
CREATE TABLE entity_tags (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tag_id          UUID NOT NULL REFERENCES tag_registry(id) ON DELETE CASCADE,
    entity_type     TEXT NOT NULL,                         -- thread, message, request, agent,
                                                           -- asset, source, dataset
    entity_id       UUID NOT NULL,
    tagged_by       TEXT DEFAULT 'system',                 -- system, user, agent
    tagged_by_id    UUID,
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(tag_id, entity_type, entity_id)
);

CREATE INDEX idx_entity_tags_entity ON entity_tags(entity_type, entity_id);
CREATE INDEX idx_entity_tags_tag ON entity_tags(tag_id);
```

### entity_topics

```sql
CREATE TABLE entity_topics (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    topic_id        UUID NOT NULL REFERENCES topic_registry(id) ON DELETE CASCADE,
    entity_type     TEXT NOT NULL,
    entity_id       UUID NOT NULL,
    relevance       NUMERIC(5,2) DEFAULT 1.0,             -- 0.0-1.0 relevance score
    assigned_by     TEXT DEFAULT 'system',
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(topic_id, entity_type, entity_id)
);

CREATE INDEX idx_entity_topics_entity ON entity_topics(entity_type, entity_id);
CREATE INDEX idx_entity_topics_topic ON entity_topics(topic_id);
```

---

## P1-Wallet: Wallet & Execution (5 tables)

### user_wallets

```sql
CREATE TABLE user_wallets (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id),
    wallet_address  TEXT NOT NULL,
    chain           TEXT NOT NULL,                         -- ethereum, solana, bitcoin, polygon
    wallet_type     TEXT DEFAULT 'external',               -- external, custodial, smart_contract
    label           TEXT DEFAULT '',                       -- user-given name
    is_primary      BOOLEAN DEFAULT FALSE,
    is_active       BOOLEAN DEFAULT TRUE,

    -- Permissions
    permissions     TEXT[] DEFAULT '{read_balance}',        -- read_balance, read_history, send, receive
    daily_send_limit NUMERIC(18,8),                        -- max daily send amount

    -- Latest snapshot ref
    latest_balance_ref JSONB DEFAULT '{}',                 -- {balance, tokens, last_synced}

    metadata        JSONB DEFAULT '{}',
    connected_at    TIMESTAMPTZ DEFAULT NOW(),
    disconnected_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(user_id, wallet_address, chain)
);

CREATE INDEX idx_wallets_user ON user_wallets(user_id) WHERE is_active = TRUE;
```

### wallet_permissions

```sql
CREATE TABLE wallet_permissions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    wallet_id       UUID NOT NULL REFERENCES user_wallets(id) ON DELETE CASCADE,
    actor_type      TEXT NOT NULL,                          -- user, agent
    actor_id        UUID NOT NULL,
    permission      TEXT NOT NULL,                          -- read_balance, read_history, send, receive
    max_amount      NUMERIC(18,8),                         -- per-transaction limit
    daily_limit     NUMERIC(18,8),                         -- daily limit
    requires_confirmation BOOLEAN DEFAULT TRUE,
    granted_by      UUID REFERENCES users(id),
    granted_at      TIMESTAMPTZ DEFAULT NOW(),
    revoked_at      TIMESTAMPTZ,

    UNIQUE(wallet_id, actor_type, actor_id, permission)
);

CREATE INDEX idx_wallet_perms_wallet ON wallet_permissions(wallet_id) WHERE revoked_at IS NULL;
CREATE INDEX idx_wallet_perms_actor ON wallet_permissions(actor_type, actor_id) WHERE revoked_at IS NULL;
```

### execution_intents

```sql
CREATE TABLE execution_intents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id),
    thread_id       UUID REFERENCES chat_threads(id),
    agent_id        UUID REFERENCES agents(id),
    request_id      TEXT DEFAULT '',

    -- Intent
    intent_type     TEXT NOT NULL,                          -- trade, swap, bridge, transfer, stake
    asset           TEXT NOT NULL,
    chain           TEXT DEFAULT '',
    side            TEXT DEFAULT '',                        -- buy, sell
    amount          NUMERIC(18,8),
    price           NUMERIC(18,8),

    -- Approval
    status          TEXT DEFAULT 'pending',                 -- pending, approved, rejected, executing,
                                                            -- complete, failed, expired
    approved_by     UUID,
    approved_at     TIMESTAMPTZ,
    rejection_reason TEXT DEFAULT '',

    -- Execution result ref
    execution_record_id UUID,                              -- ref to execution_records

    -- Risk
    risk_assessment JSONB DEFAULT '{}',                    -- {risk_score, warnings, checks_passed}

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    expires_at      TIMESTAMPTZ                            -- auto-expire if not approved
);

CREATE INDEX idx_intents_user ON execution_intents(user_id, created_at DESC);
CREATE INDEX idx_intents_status ON execution_intents(status) WHERE status IN ('pending', 'executing');
```

### execution_records

```sql
CREATE TABLE execution_records (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    intent_id       UUID REFERENCES execution_intents(id),
    user_id         UUID NOT NULL REFERENCES users(id),
    thread_id       UUID REFERENCES chat_threads(id),

    -- Execution
    execution_type  TEXT NOT NULL,                          -- order_fill, swap, bridge, transfer
    asset           TEXT NOT NULL,
    chain           TEXT DEFAULT '',
    side            TEXT DEFAULT '',
    amount          NUMERIC(18,8),
    price           NUMERIC(18,8),
    fee             NUMERIC(18,8) DEFAULT 0,

    -- Result
    status          TEXT NOT NULL,                          -- complete, partial, failed
    tx_hash         TEXT DEFAULT '',
    external_ref    TEXT DEFAULT '',                        -- exchange order ID
    error_message   TEXT DEFAULT '',

    -- Full execution history lives in analytical layer, not here
    metadata        JSONB DEFAULT '{}',
    executed_at     TIMESTAMPTZ DEFAULT NOW(),
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_exec_user ON execution_records(user_id, created_at DESC);
CREATE INDEX idx_exec_intent ON execution_records(intent_id) WHERE intent_id IS NOT NULL;
```

### portfolio_snapshot_refs

```sql
CREATE TABLE portfolio_snapshot_refs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id),
    snapshot_type   TEXT DEFAULT 'full',                    -- full, positions_only, balances_only

    -- Lightweight summary (full data in analytical layer)
    total_value_usd NUMERIC(18,2),
    total_pnl_usd   NUMERIC(18,2),
    positions_count INTEGER DEFAULT 0,
    wallets_count   INTEGER DEFAULT 0,

    -- Summary data
    positions_summary JSONB DEFAULT '[]',                  -- [{asset, size, value, pnl_pct}]
    balances_summary  JSONB DEFAULT '{}',                  -- {chain: {token: amount}}

    -- Source
    data_source     TEXT DEFAULT '',                        -- exchange, onchain, manual
    snapshot_source_ref TEXT DEFAULT '',                    -- ref to analytical layer

    metadata        JSONB DEFAULT '{}',
    snapped_at      TIMESTAMPTZ DEFAULT NOW(),
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_portfolio_user ON portfolio_snapshot_refs(user_id, snapped_at DESC);
```

---

## P2-Search: Full-Text Search Layer

```sql
-- Add FTS to messages
ALTER TABLE chat_messages ADD COLUMN search_vector tsvector
    GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(text_content, ''))
    ) STORED;
CREATE INDEX idx_messages_search ON chat_messages USING GIN(search_vector);

-- Add FTS to threads
ALTER TABLE chat_threads ADD COLUMN search_vector tsvector
    GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(title, '') || ' ' || coalesce(description, ''))
    ) STORED;
CREATE INDEX idx_threads_search ON chat_threads USING GIN(search_vector);

-- Search API supports:
-- Search by message content
-- Search by thread title/description
-- Filter by tag, topic, asset, agent, thread_type, date range
-- Filter by sender_type, message_type, content type
```

---

## JSONB Strategy

**Use JSONB for:**
- metadata fields (extension points)
- Provider-specific payloads
- Widget payloads (typed per widget_type)
- Tool call arguments/results
- Schema evolution fields
- Rare/experimental fields
- Feature bundles, pricing snapshots

**Do NOT use JSONB for:**
- IDs, relations, foreign keys
- Scopes (thread_id, message_id, etc.)
- Statuses, types
- Timestamps
- Ownership
- Routing
- Permissions

**JSONB rules:**
- Values < 2 KiB (avoid TOAST cliff)
- GIN index with `jsonb_path_ops` for containment queries
- Expression indexes for hot query paths: `CREATE INDEX ON ... ((metadata->>'key'))`

---

## Versioning Strategy

| What | How |
|---|---|
| Widget payload schemas | `payload_schema_version` field on widgets |
| Agent configs | `version` field on agent_configs, is_active flag |
| Prompt templates | `prompt_version` field on agent_profiles |
| Feature bundle schemas | `bundle_version` field on context_snapshots |
| Message part schemas | `structured` JSONB with implicit version |
| DB schema | Alembic migrations |

---

## Migration Plan

### Phase 1: P0 tables (Week 2-3)
```
alembic/versions/001_users.py
alembic/versions/002_chat_threads.py
alembic/versions/003_chat_messages_and_parts.py
alembic/versions/004_widgets.py
alembic/versions/005_llm_transactions.py
alembic/versions/006_context_snapshots.py
alembic/versions/007_request_records.py
alembic/versions/008_tool_calls.py
alembic/versions/009_audit_events.py
```

### Phase 2: P1 tables (Week 4-6)
```
alembic/versions/010_agents.py
alembic/versions/011_agent_system.py          -- profiles, configs, filters, sources
alembic/versions/012_agent_execution.py       -- runs, schedules, alerts, messages
alembic/versions/013_attachments_audio.py
alembic/versions/014_tags_topics.py
alembic/versions/015_wallet_execution.py
```

### Phase 3: Search + backfill (Week 6-7)
```
alembic/versions/016_fts_indexes.py
alembic/versions/017_backfill_existing_data.py
```

### Backfill Strategy (Stripe's 4-phase)
1. **Dual-write:** New code writes to both old and new tables
2. **Backfill:** Migrate historical data from old tables
3. **Verify:** Compare old vs new, fix discrepancies
4. **Cutover:** Switch reads to new tables, deprecate old

---

## Table Count Summary

| Group | Tables | Priority |
|---|---|---|
| P0-Core | 12 | Before prod |
| P0-Request | 4 | Before prod |
| P0-Ops | 2 | Before prod |
| P1-Agent | 10 | Sprint after prod |
| P1-Media | 3 | Sprint after prod |
| P1-Metadata | 4 | Sprint after prod |
| P1-Wallet | 5 | Sprint after prod |
| **Total** | **40** | |

---

## Schema Evolution Rules

1. New fields start in JSONB `metadata`. Promote to column when >30% of queries filter on them
2. All tables have `metadata JSONB DEFAULT '{}'` for extension
3. Alembic for all DDL changes — never raw SQL in production
4. Backward-compatible: add columns, don't rename/drop without migration plan
5. Soft delete everywhere (`deleted_at`) — never hard delete user data
6. Append-only for audit tables (llm_transactions, credit_ledger, audit_events, state_transitions)

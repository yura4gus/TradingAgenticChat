# Database Architecture Design: RateXAI Financial Chat Platform

> **Date:** 2026-03-12 | **Status:** Final research + recommendation
> **Context:** Evolving financial AI chat with 5-10+ LLM providers, DeFi/wallet integration, knowledge graphs

---

## 1. Decision: PostgreSQL-only with JSONB

### Why NOT MongoDB

LibreChat chose MongoDB for `Schema.Types.Mixed` flexibility. But:

1. **PostgreSQL JSONB = MongoDB Mixed** — same flexibility, no second database
2. **We already have PostgreSQL** — adding MongoDB = +1 infra component, +1 ops burden, cross-DB consistency headaches
3. **Vercel AI SDK + Open WebUI v0.8.0** both independently converged on PostgreSQL with JSONB for multi-provider AI chat
4. **Danny Avila (LibreChat maintainer)** estimated ~1 month to migrate off MongoDB. Community endorsed FerretDB (MongoDB wire protocol on PostgreSQL) as compromise — proving PostgreSQL is sufficient
5. **Our LLM layer already normalizes** — `LLMResponse(text, model, provider, usage)` means provider differences are handled in code, not schema
6. **Financial data needs ACID** — wallet balances, credit ledger, positions need transactions. MongoDB multi-doc transactions are bolted on; PostgreSQL ACID is native

### Architecture Evolution Path

```
Phase 1 (NOW):     PostgreSQL (source of truth) + Redis (sessions, cache, locks)
Phase 2 (Graphiti): + Neo4j (episodic memory, knowledge graph)
Phase 3 (Scale):    + TimescaleDB extension (analytics, no new DB)
```

### JSONB Performance Rules

- **JSONB values < 2 KiB** — avoid TOAST decompression cliff (2-10x slowdown)
- **GIN index with `jsonb_path_ops`** — for containment queries (`@>`)
- **Expression indexes** — `CREATE INDEX ON messages ((metadata->>'provider'))` for equality on hot paths
- **Never store entire conversations as single JSONB blobs** — always one row per message

---

## 2. Current Schema (What Exists)

```sql
chat_profiles      -- user_id PK, profile_json JSONB
chat_credits       -- user_id FK, balance, tier, deposit
chat_history       -- DEAD: append_message() never called
chat_credit_ledger -- Append-only billing audit (working correctly)
```

**Problems:**
- `chat_history` has no `conversation_id` (only `session_id`)
- No `parent_id` for message branching
- `content` is TEXT, can't store multimodal parts
- No per-message `provider`/`model` tracking
- No LLM transaction logging
- No financial state snapshots linked to messages

---

## 3. New Schema Design

### Design Principles

1. **Strict columns for query-critical fields** — user_id, conversation_id, parent_id, role, provider, model, status
2. **JSONB for variable-shape data** — message parts, tool calls, token usage, provider metadata, financial context
3. **Separate tables for separate concerns** — messages, transactions, snapshots, positions
4. **Append-only for audit** — credit_ledger, llm_transactions (immutable)
5. **Soft delete everywhere** — `deleted_at` instead of DELETE
6. **UUID primary keys** — for distributed ID generation (no sequence coordination)

### 3.1 Conversations

```sql
CREATE TABLE conversations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         TEXT NOT NULL,
    title           TEXT DEFAULT 'New Chat',
    asset           TEXT DEFAULT '',              -- primary asset context
    endpoint        TEXT DEFAULT '',              -- "anthropic", "qwen", "multi"
    model           TEXT DEFAULT '',              -- last used model

    -- Embedding context (RateXAI Legacy integration)
    parent_app      TEXT DEFAULT 'chat',          -- "chat", "wallet", "defi", "portfolio"
    external_ref    TEXT,                         -- reference ID from legacy system

    -- State
    is_archived     BOOLEAN DEFAULT FALSE,
    tags            TEXT[] DEFAULT '{}',
    metadata        JSONB DEFAULT '{}',           -- flexible: source, trigger, etc.

    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ                   -- soft delete
);

CREATE INDEX idx_conv_user ON conversations(user_id, updated_at DESC)
    WHERE deleted_at IS NULL;
CREATE INDEX idx_conv_asset ON conversations(user_id, asset)
    WHERE deleted_at IS NULL;
CREATE INDEX idx_conv_parent_app ON conversations(parent_app, user_id)
    WHERE deleted_at IS NULL;
```

**Why `parent_app`**: When embedded in Legacy RateXAI, conversations from wallet, DeFi, portfolio contexts are tagged. Enables filtering: "show me all DeFi-related conversations."

### 3.2 Messages

```sql
CREATE TABLE messages (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id          TEXT UNIQUE NOT NULL,          -- client-generated UUID (idempotency)
    conversation_id     UUID NOT NULL REFERENCES conversations(id),
    parent_message_id   TEXT,                          -- for branching/edit/regenerate tree
    user_id             TEXT NOT NULL,

    -- Content
    role                TEXT NOT NULL,                  -- "user", "assistant", "system", "tool"
    content             TEXT DEFAULT '',                -- plain text (primary content)
    parts               JSONB DEFAULT '[]',            -- multimodal: [{type: "text", text: "..."},
                                                       --              {type: "tool_call", id: "...", name: "...", args: {...}},
                                                       --              {type: "tool_result", id: "...", output: "..."},
                                                       --              {type: "image", url: "..."},
                                                       --              {type: "widget", widget_type: "LEVELS", html: "..."}]

    -- Provider info
    provider            TEXT DEFAULT '',               -- "anthropic", "qwen", "demo"
    model               TEXT DEFAULT '',               -- "claude-sonnet-4-20250514", "qwen3:8b"

    -- Lifecycle
    status              TEXT DEFAULT 'created',        -- created → streaming → complete → error
    unfinished          BOOLEAN DEFAULT FALSE,         -- true during streaming
    error               BOOLEAN DEFAULT FALSE,
    error_message       TEXT DEFAULT '',
    finish_reason       TEXT DEFAULT '',               -- "stop", "max_tokens", "tool_use"

    -- Token accounting (per message)
    token_count         INTEGER DEFAULT 0,             -- total tokens for this message
    prompt_tokens       INTEGER DEFAULT 0,
    completion_tokens   INTEGER DEFAULT 0,

    -- Financial context at time of message
    asset_symbol        TEXT DEFAULT '',
    asset_price_at      NUMERIC(18,8),                 -- price when message was created
    snapshot_id         UUID,                           -- ref to context_snapshot used

    -- Flexible metadata
    metadata            JSONB DEFAULT '{}',            -- {request_id, command, widgets_built,
                                                       --  source_tracker, cost_breakdown, etc.}

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_msg_conversation ON messages(conversation_id, created_at);
CREATE INDEX idx_msg_user ON messages(user_id, created_at DESC);
CREATE INDEX idx_msg_message_id ON messages(message_id);
CREATE INDEX idx_msg_parent ON messages(parent_message_id) WHERE parent_message_id IS NOT NULL;
CREATE INDEX idx_msg_status ON messages(status) WHERE status != 'complete';
CREATE INDEX idx_msg_provider ON messages(provider) WHERE provider != '';
```

**Key design decisions:**

- **`content` TEXT + `parts` JSONB**: `content` is the simple searchable text. `parts` is the structured multimodal array (like LibreChat). This covers all providers — text-only stores content, multimodal stores parts.
- **`parent_message_id`**: Enables conversation tree for edit/regenerate without full event sourcing.
- **`asset_price_at`**: Captures financial context at the moment of the message — critical for trade analysis ("what did the AI say when BTC was at 50k?").
- **`snapshot_id`**: Links to the market snapshot used for this response — full audit trail.
- **`status` lifecycle**: `created` (saved before LLM call) → `streaming` (chunks being emitted) → `complete` (final) → `error` (failed).

### 3.3 LLM Transactions (append-only audit log)

```sql
CREATE TABLE llm_transactions (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             TEXT NOT NULL,
    conversation_id     UUID REFERENCES conversations(id),
    message_id          TEXT,                          -- ref to response message
    request_id          TEXT DEFAULT '',

    -- Provider details
    provider            TEXT NOT NULL,                 -- "anthropic", "qwen", "openai", "google"
    model               TEXT NOT NULL,
    endpoint            TEXT DEFAULT '',               -- API endpoint URL (anonymized)

    -- Token accounting (detailed)
    prompt_tokens       INTEGER DEFAULT 0,
    completion_tokens   INTEGER DEFAULT 0,
    total_tokens        INTEGER DEFAULT 0,
    cache_read_tokens   INTEGER DEFAULT 0,            -- Anthropic prompt caching
    cache_write_tokens  INTEGER DEFAULT 0,
    reasoning_tokens    INTEGER DEFAULT 0,            -- o1/thinking tokens

    -- Cost
    raw_cost            NUMERIC(12,8) DEFAULT 0,      -- actual $ cost
    credits_charged     INTEGER DEFAULT 0,             -- internal credits

    -- Performance
    latency_ms          INTEGER DEFAULT 0,
    time_to_first_token_ms INTEGER DEFAULT 0,         -- streaming TTFT

    -- Context
    status              TEXT DEFAULT 'ok',             -- ok, error, cancelled, timeout
    context             TEXT DEFAULT 'message',        -- message, title_gen, summary,
                                                       -- process_update, widget_data
    finish_reason       TEXT DEFAULT '',
    error_message       TEXT DEFAULT '',

    -- Flexible
    metadata            JSONB DEFAULT '{}',            -- {temperature, max_tokens, tools_used, etc.}

    created_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_llm_tx_user ON llm_transactions(user_id, created_at DESC);
CREATE INDEX idx_llm_tx_conversation ON llm_transactions(conversation_id);
CREATE INDEX idx_llm_tx_provider ON llm_transactions(provider, created_at DESC);
CREATE INDEX idx_llm_tx_model ON llm_transactions(model, created_at DESC);
```

**Why separate from messages:**
- One message can trigger multiple LLM calls (widget data + summary + process update = 3 calls)
- LLM transactions are immutable audit log (like credit_ledger)
- Analytics queries on LLM usage are independent of chat queries

### 3.4 Context Snapshots

```sql
CREATE TABLE context_snapshots (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         TEXT NOT NULL,
    asset           TEXT NOT NULL,

    -- Market state at snapshot time
    price           NUMERIC(18,8),
    technical       JSONB DEFAULT '{}',           -- {indicators, levels, ohlcv_summary}
    onchain         JSONB DEFAULT '{}',           -- {quick_stats, whale_flows, creator_info}
    sentiment       JSONB DEFAULT '{}',           -- {fear_greed, social, funding_rate}

    -- Portfolio state
    portfolio       JSONB DEFAULT '{}',           -- {holdings, total_value, cash_position}
    positions       JSONB DEFAULT '[]',           -- open positions at this moment

    -- Sources used
    sources         JSONB DEFAULT '[]',           -- [{provider, source_type, freshness, latency_ms}]
    data_mode       TEXT DEFAULT 'unknown',       -- "live", "demo", "mixed"

    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_snapshot_user_asset ON context_snapshots(user_id, asset, created_at DESC);
```

**Why snapshots matter**: When LLM says "BTC looks bullish at support", you need to know WHAT data it saw. Links message → snapshot → actual market data at that moment.

### 3.5 Tool Calls (for agent tool use tracking)

```sql
CREATE TABLE tool_calls (
    id                  BIGSERIAL PRIMARY KEY,
    conversation_id     UUID REFERENCES conversations(id),
    message_id          TEXT NOT NULL,                 -- which message triggered/contains this
    user_id             TEXT NOT NULL,

    tool_name           TEXT NOT NULL,                 -- "get_levels", "get_whale_tracker", etc.
    tool_input          JSONB DEFAULT '{}',
    tool_output         JSONB DEFAULT '{}',            -- keep < 2KiB, truncate if needed

    -- Provider that served this tool
    provider            TEXT DEFAULT '',               -- "mcp_technical", "mcp_onchain", etc.
    latency_ms          INTEGER DEFAULT 0,
    status              TEXT DEFAULT 'ok',             -- ok, error, timeout, circuit_broken
    error_message       TEXT DEFAULT '',

    created_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_tool_conversation ON tool_calls(conversation_id, created_at);
CREATE INDEX idx_tool_name ON tool_calls(tool_name, created_at DESC);
```

### 3.6 Wallet & DeFi State (future-ready)

```sql
CREATE TABLE wallet_snapshots (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         TEXT NOT NULL,
    wallet_address  TEXT NOT NULL,
    chain           TEXT NOT NULL,                -- "ethereum", "solana", "arbitrum", etc.

    -- Balance state
    native_balance  NUMERIC(36,18),
    token_balances  JSONB DEFAULT '[]',           -- [{token, symbol, balance, value_usd}]

    -- DeFi positions
    defi_positions  JSONB DEFAULT '[]',           -- [{protocol, type, value_usd, apy, health_factor}]

    -- NFTs (optional)
    nft_count       INTEGER DEFAULT 0,

    total_value_usd NUMERIC(18,2),
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_wallet_user ON wallet_snapshots(user_id, created_at DESC);
CREATE INDEX idx_wallet_chain ON wallet_snapshots(user_id, chain);
```

**Why**: When LLM needs wallet context for analysis, it reads latest snapshot. When user asks "what was my portfolio last week?", query by date.

### 3.7 Updated Profiles (replacing chat_profiles)

```sql
CREATE TABLE user_profiles (
    user_id             TEXT PRIMARY KEY,

    -- Structured (queryable)
    risk_profile        TEXT DEFAULT 'balanced',      -- conservative|balanced|aggressive
    trading_style       TEXT DEFAULT 'swing',         -- scalp|day|swing|long|position
    experience_level    TEXT DEFAULT 'beginner',
    subscription_tier   TEXT DEFAULT 'free',          -- free|pro|elite
    language            TEXT DEFAULT 'en',
    timezone            TEXT DEFAULT 'UTC',
    onboarded           BOOLEAN DEFAULT FALSE,

    -- Semi-structured (flexible, evolving)
    goals               TEXT[] DEFAULT '{}',
    preferred_assets    TEXT[] DEFAULT '{BTC,ETH,SOL}',
    rm_defaults         JSONB DEFAULT '{}',           -- RiskManagementDefaults
    risk_config         JSONB DEFAULT '{}',           -- auto-generated
    analysis_config     JSONB DEFAULT '{}',
    widget_config       JSONB DEFAULT '{}',
    hotkeys             JSONB,

    -- Legacy integration
    external_user_id    TEXT,                         -- RateXAI Legacy user ID

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);
```

### 3.8 Updated Credit Ledger (keep as-is, already correct)

Existing `chat_credit_ledger` is well-designed — append-only with balance_before/balance_after. No changes needed.

---

## 4. Query Patterns

### 4.1 Chat Queries

```sql
-- Load conversation history (most common query)
SELECT message_id, role, content, parts, provider, model, status,
       token_count, asset_symbol, metadata, created_at
FROM messages
WHERE conversation_id = $1
ORDER BY created_at
LIMIT 100;

-- Load active branch (for edit/regenerate tree)
WITH RECURSIVE branch AS (
    SELECT * FROM messages WHERE message_id = $1  -- leaf message
    UNION ALL
    SELECT m.* FROM messages m
    JOIN branch b ON m.message_id = b.parent_message_id
)
SELECT * FROM branch ORDER BY created_at;

-- Search messages
SELECT m.*, c.title, c.asset
FROM messages m
JOIN conversations c ON m.conversation_id = c.id
WHERE m.user_id = $1
  AND m.content ILIKE '%' || $2 || '%'
ORDER BY m.created_at DESC
LIMIT 20;

-- Full-text search (when needed)
-- CREATE INDEX idx_msg_fts ON messages USING GIN (to_tsvector('english', content));
-- SELECT * FROM messages WHERE to_tsvector('english', content) @@ plainto_tsquery($1);
```

### 4.2 LLM Analytics Queries

```sql
-- Token usage by provider (last 30 days)
SELECT provider, model,
       COUNT(*) as calls,
       SUM(total_tokens) as total_tokens,
       SUM(raw_cost) as total_cost,
       AVG(latency_ms) as avg_latency
FROM llm_transactions
WHERE user_id = $1 AND created_at > NOW() - INTERVAL '30 days'
GROUP BY provider, model
ORDER BY total_cost DESC;

-- Failed LLM calls (debugging)
SELECT * FROM llm_transactions
WHERE status != 'ok' AND created_at > NOW() - INTERVAL '24 hours'
ORDER BY created_at DESC;

-- Per-conversation cost
SELECT conversation_id, SUM(credits_charged) as total_credits
FROM llm_transactions
WHERE user_id = $1
GROUP BY conversation_id
ORDER BY total_credits DESC;
```

### 4.3 Financial Context Queries

```sql
-- LLM context window assembly (what to pass to prompt)
-- Tier 1: Profile + current financial state (always included)
SELECT * FROM user_profiles WHERE user_id = $1;
SELECT * FROM wallet_snapshots WHERE user_id = $1 ORDER BY created_at DESC LIMIT 1;

-- Tier 2: Recent conversation branch (included based on token budget)
SELECT content, role, asset_symbol FROM messages
WHERE conversation_id = $1 ORDER BY created_at DESC LIMIT 20;

-- Tier 3: Context snapshot used for analysis (on demand)
SELECT * FROM context_snapshots WHERE id = $1;
```

### 4.4 Legacy Integration Queries

```sql
-- Find conversations from wallet context
SELECT * FROM conversations
WHERE user_id = $1 AND parent_app = 'wallet'
ORDER BY updated_at DESC;

-- Link external user
SELECT * FROM user_profiles WHERE external_user_id = $1;
```

---

## 5. Migration Strategy

### From Current Schema to New

```sql
-- 1. Create new tables (non-breaking)
CREATE TABLE conversations (...);
CREATE TABLE messages (...);
CREATE TABLE llm_transactions (...);
CREATE TABLE context_snapshots (...);
CREATE TABLE tool_calls (...);
CREATE TABLE wallet_snapshots (...);

-- 2. Migrate profiles (one-time)
INSERT INTO user_profiles (user_id, ...)
SELECT user_id, profile_json->>'risk_profile', ...
FROM chat_profiles;

-- 3. Keep chat_credits as-is (rename later)
-- 4. Keep chat_credit_ledger as-is (working correctly)
-- 5. chat_history stays for backward compat, new code writes to messages
-- 6. Drop chat_history after migration verified
```

### Database Migration Tool

Add `alembic` for schema migrations:
```
pyproject.toml: add alembic, asyncpg
alembic/versions/001_initial_schema.py
alembic/versions/002_add_wallet_snapshots.py
```

---

## 6. Implementation Priority

| Priority | Table | Why |
|----------|-------|-----|
| **P0** | `conversations` | Foundation for message persistence |
| **P0** | `messages` | Fixes the core bug (history not saved) |
| **P0** | `llm_transactions` | LLM cost tracking, debugging |
| **P1** | `context_snapshots` | Audit trail for AI decisions |
| **P1** | `tool_calls` | MCP provider observability |
| **P1** | `user_profiles` (updated) | Replace JSONB blob with structured fields |
| **P2** | `wallet_snapshots` | When wallet integration starts |
| **P2** | Full-text search indexes | When search feature is built |

---

## 7. Schema Evolution Strategy

For unpredictable future requirements:

1. **Structured columns for fields you QUERY on** — `provider`, `model`, `status`, `asset`, `role`
2. **JSONB for fields you STORE and occasionally filter** — `metadata`, `parts`, `rm_defaults`
3. **New tables for new domains** — `wallet_snapshots`, `news_events`, `alert_history`
4. **Alembic migrations** — version-controlled, reversible schema changes
5. **Never break existing JSONB structure** — add keys, never remove. Old code ignores new keys.

### When to promote JSONB → column

Promote a JSONB field to a dedicated column when:
- You're indexing it (expression index → real column is cleaner)
- You're filtering on it in >30% of queries
- You need foreign key constraints
- The field's type is stable and unlikely to change

---

## 8. Integration Points

### RateXAI Legacy
- `user_profiles.external_user_id` → links to Legacy user system
- `conversations.parent_app` + `external_ref` → traces origin
- Shared PostgreSQL or API-based sync — TBD based on Legacy architecture

### Wallet / DeFi
- `wallet_snapshots` → periodic snapshots of on-chain state
- Linked to `context_snapshots` for LLM context
- Chain-agnostic design (chain column supports any network)

### Knowledge Graph (Neo4j/Graphiti)
- PostgreSQL = "what happened" (messages, transactions, snapshots)
- Neo4j = "what does it mean" (patterns, relationships, episodic memory)
- Redis = "what's happening now" (session state, caches, locks)
- Bridge: `message_id` and `snapshot_id` as foreign keys between systems

### Analytics
- Phase 1: Direct PostgreSQL queries on `llm_transactions` + `messages`
- Phase 2: TimescaleDB hypertable for `llm_transactions` (time-series optimization, still PostgreSQL)
- Phase 3: ClickHouse if query volume warrants it (unlikely before 100M+ rows)

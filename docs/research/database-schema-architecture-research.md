# Database Schema & Architecture Research for Trading Agentic Chat

> **Date:** 2026-03-12 | **Status:** Research complete

---

## Table of Contents

1. [Trading/Financial Chat Platform Schemas](#1-tradingfinancial-chat-platform-schemas)
2. [AI Assistant Platforms with Financial Integration](#2-ai-assistant-platforms-with-financial-integration)
3. [Multi-Tenant AI Chat with Evolving Schema](#3-multi-tenant-ai-chat-with-evolving-schema)
4. [DeFi/Crypto Platform Data Storage](#4-deficrypto-platform-data-storage)
5. [PostgreSQL JSONB at Scale](#5-postgresql-jsonb-at-scale)
6. [Event Sourcing for Financial Chat](#6-event-sourcing-for-financial-chat)
7. [Schema Evolution Patterns](#7-schema-evolution-patterns)
8. [Synthesized Recommendations for RateXAI](#8-synthesized-recommendations-for-ratexai)

---

## 1. Trading/Financial Chat Platform Schemas

### 1.1 Bloomberg Terminal (IB / Instant Bloomberg)

Bloomberg's messaging system processes ~30 million chat messages per day and ~1.4 billion total messages across all channels. Key architectural decisions:

- **Client-server on multiprocessor Unix** with proprietary middleware built before modern open-source tools existed.
- **Chat messages carry structured financial metadata**: IB captures security details, metadata, and intent with NLP, bringing structure to unstructured chat. Trades can be completed with a single word ("mine" or "yours").
- **Storage tiers**: In-memory stores (Redis-like) for hot data, cold storage (S3/HDFS) for historical prices. Time-series databases for market data analytics.
- **Ingestion layer**: Kafka/Flink-style streaming for market feeds, APIs, and logs.
- **Audit logging**: Distributed tracing, high-resolution metrics (p99, p99.9 latency), and comprehensive audit logging are mandatory for regulatory compliance.

**Key takeaway**: Bloomberg treats chat messages and financial data as a unified stream. Messages reference securities, and the system enriches unstructured chat with structured financial context automatically.

### 1.2 TradingView

TradingView's publicly available backend uses **Python + PostgreSQL** for chart storage (layouts, drawing templates, indicator templates). Their charting data uses the Datafeed API pattern where external data sources feed into the platform.

- Chart storage backend: PostgreSQL via Django ORM
- Market data: Separate time-series infrastructure (GridDB fork for high-performance IoT/time-series)
- Chat system: Proprietary, not publicly documented

**Key takeaway**: Even TradingView separates chart/financial data storage (PostgreSQL) from real-time market data (specialized time-series DB).

### 1.3 eToro Social Trading

eToro's CopyTrader processes millions of actions per minute with real-time trade execution across all follower accounts:

- **Architecture**: Cloud-based microservices, real-time trading engines, risk-scoring systems, social network architecture
- **Data model concerns**: Multi-wallet tracking, risk scores per portfolio, copy relationships (trader -> followers), position mirroring with weighted allocation
- **Copy trade model**: When copying, the system calculates position weight based on `(copied_user_trade_value / copied_user_total_portfolio_value) * copier_allocation`

**Key takeaway**: Social trading requires a graph-like relationship model (trader -> followers) combined with real-time position state replication. The "copy" relationship is a first-class entity with its own lifecycle.

### 1.4 Discord & Slack Message Storage (Reference for Scale)

**Discord's evolution:**
- 2015: MongoDB (100M messages, hit RAM limits)
- 2017: Cassandra (12 nodes, billions of messages)
- 2022: Cassandra struggling (177 nodes, trillions of messages)
- 2023+: Migrated to ScyllaDB (C++, shard-per-core, no GC pauses)

**Schema design**: Compound primary key `(channel_id, bucket)` with `message_id` as clustering column. Time-bucketed partitioning.

**Slack's approach:**
- MySQL since day one, scaled with Vitess
- 65+ billion daily queries, 9+ PB storage, thousands of DB nodes (2020)
- SQL-based at trillion-message scale

**Key takeaway**: Both platforms operate their own message storage infrastructure. PostgreSQL wasn't chosen by either at trillion-message scale, but at RateXAI's expected scale (millions of messages, not trillions), PostgreSQL with proper indexing and partitioning is more than sufficient.

---

## 2. AI Assistant Platforms with Financial Integration

### 2.1 LibreChat Schema (Primary Reference)

LibreChat uses MongoDB with Mongoose ODM. Its schema is the closest reference for RateXAI:

**Message model:**
```javascript
Message {
  messageId: UUID,
  conversationId: UUID,
  parentMessageId: UUID,      // tree structure for branching
  sender: "user" | "assistant" | "system",
  text: String,
  isCreatedByUser: Boolean,
  model: String,              // "gpt-4", "claude-3"
  endpoint: String,           // "openAI", "anthropic"
  tokenCount: Number,
  unfinished: Boolean,        // streaming state
  cancelled: Boolean,
  error: Boolean,
  createdAt: Date,
  updatedAt: Date,
}
// Indexes: {conversationId: 1, createdAt: 1}, {user: 1, createdAt: -1}
```

**Conversation model:**
```javascript
Conversation {
  conversationId: UUID,
  user: ObjectId,
  title: String,
  endpoint: String,
  model: String,
  createdAt: Date,
  updatedAt: Date,
}
```

**Transaction model (LLM cost tracking):**
```javascript
Transaction {
  user: ObjectId,
  conversationId: UUID,
  messageId: UUID,
  model: String,
  endpoint: String,
  tokenUsage: { prompt: Number, completion: Number, total: Number },
  rawAmount: Number,
  rate: Number,
  context: "message" | "title_generation" | "summary",
  createdAt: Date,
}
```

**Key architectural decisions:**
- Messages form a DAG via `parentMessageId` (enables branching/editing)
- Tree stored flat, reconstructed via backward traversal with cycle detection
- Two-phase write: message created before LLM call, updated after completion
- TTL indexes for automatic expiration
- MeiliSearch integration for full-text search
- Cursor-based pagination for conversation lists
- Bulk upsert via `bulkWrite()` for batch operations

### 2.2 Supabase AI Assistant Pattern

Supabase recommends PostgreSQL + pgvector for AI assistants:
- Conversation history in regular tables
- Vector embeddings alongside relational data for RAG
- Structured data management for financial queries
- pgvector for semantic search across conversation history

### 2.3 Financial AI Bot Patterns

Production financial AI assistants typically use:
- **Read-only database roles** for AI-generated queries
- **Schema clarity**: Clear table/column names so AI models generate accurate SQL
- **Monitoring**: Track frequency and cost of AI-generated queries
- **Vector storage**: pgvector for embedding-based retrieval alongside relational joins

---

## 3. Multi-Tenant AI Chat with Evolving Schema

### 3.1 The Core Challenge

When LLM providers change response formats, add new fields, or deprecate features, the database schema must accommodate these changes without breaking existing data.

### 3.2 LibreChat's Approach

LibreChat chose MongoDB specifically for this reason:

> "MongoDB's flexible, schema-less document model is essential for LibreChat, as it needs to store various types of data without being constrained by a rigid table structure."

- Provider-specific fields stored as nested documents
- New LLM providers added without schema migration
- Message content is a flexible text field that can contain markdown, code, tool calls, etc.

### 3.3 PostgreSQL Equivalent: Hybrid Model

For PostgreSQL, the production-proven pattern is:

```sql
CREATE TABLE messages (
    -- Stable, always-present fields as typed columns
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id),
    parent_id       UUID REFERENCES messages(id),
    user_id         UUID NOT NULL,
    role            TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system', 'tool')),
    content         TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- LLM provider info (stable across providers)
    provider        TEXT,        -- 'anthropic', 'openai', 'qwen'
    model           TEXT,        -- 'claude-sonnet-4-20250514'
    token_count     INTEGER,

    -- Provider-specific and evolving fields in JSONB
    metadata        JSONB NOT NULL DEFAULT '{}',
    -- Example metadata: {
    --   "tool_calls": [...],
    --   "finish_reason": "stop",
    --   "anthropic_cache_read_tokens": 1234,
    --   "streaming_state": "complete",
    --   "widget_refs": ["widget_123"],
    --   "cost_usd": 0.003
    -- }

    -- Indexes
    CONSTRAINT messages_conversation_created
        FOREIGN KEY (conversation_id) REFERENCES conversations(id)
);

CREATE INDEX idx_messages_conv_created ON messages (conversation_id, created_at);
CREATE INDEX idx_messages_user_created ON messages (user_id, created_at DESC);
CREATE INDEX idx_messages_metadata ON messages USING GIN (metadata jsonb_path_ops);
```

**Rule of thumb**: If you query by it in WHERE clauses regularly, make it a column. If it varies by provider or changes frequently, put it in JSONB.

---

## 4. DeFi/Crypto Platform Data Storage

### 4.1 Multi-Chain Wallet State

Based on CoinDesk Data's production architecture and open-source projects (Perfi, SimpleFi, WeaverFi):

```sql
-- Wallet addresses across chains
CREATE TABLE wallets (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id),
    address         TEXT NOT NULL,
    chain           TEXT NOT NULL,     -- 'ethereum', 'solana', 'polygon'
    label           TEXT DEFAULT '',
    is_primary      BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (address, chain)
);
CREATE INDEX idx_wallets_user ON wallets (user_id);

-- Token balances (updated periodically)
CREATE TABLE wallet_balances (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    wallet_id       UUID NOT NULL REFERENCES wallets(id),
    token_address   TEXT NOT NULL,     -- contract address or 'native'
    token_symbol    TEXT NOT NULL,
    chain           TEXT NOT NULL,
    balance_raw     NUMERIC NOT NULL,  -- raw balance (wei, lamports, etc.)
    balance_usd     NUMERIC,
    price_usd       NUMERIC,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (wallet_id, token_address, chain)
);
```

### 4.2 DeFi Positions Across Protocols

```sql
CREATE TABLE defi_positions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    wallet_id       UUID NOT NULL REFERENCES wallets(id),
    protocol        TEXT NOT NULL,     -- 'aave_v3', 'uniswap_v3', 'lido'
    chain           TEXT NOT NULL,
    position_type   TEXT NOT NULL,     -- 'lending', 'borrowing', 'lp', 'staking', 'farming'

    -- Core position data
    token_address   TEXT NOT NULL,
    token_symbol    TEXT NOT NULL,
    amount          NUMERIC NOT NULL,
    value_usd       NUMERIC,

    -- Protocol-specific data (varies by protocol)
    position_data   JSONB NOT NULL DEFAULT '{}',
    -- Examples:
    -- Aave: {"health_factor": 1.8, "apy": 3.2, "is_collateral": true}
    -- Uniswap LP: {"pool": "ETH/USDC", "fee_tier": 3000, "range": [1800, 2200], "il_pct": -2.3}
    -- Lido: {"staking_apy": 4.1, "withdrawal_pending": false}

    status          TEXT DEFAULT 'active',
    opened_at       TIMESTAMPTZ,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_defi_positions_wallet ON defi_positions (wallet_id);
CREATE INDEX idx_defi_positions_protocol ON defi_positions (protocol, chain);
CREATE INDEX idx_defi_positions_data ON defi_positions USING GIN (position_data jsonb_path_ops);
```

### 4.3 Bridge Transaction History

```sql
CREATE TABLE bridge_transactions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL,

    -- Source chain
    src_chain       TEXT NOT NULL,
    src_tx_hash     TEXT NOT NULL,
    src_token       TEXT NOT NULL,
    src_amount      NUMERIC NOT NULL,

    -- Destination chain
    dst_chain       TEXT NOT NULL,
    dst_tx_hash     TEXT,              -- NULL until confirmed
    dst_token       TEXT NOT NULL,
    dst_amount      NUMERIC,           -- NULL until confirmed

    -- Bridge details
    bridge_protocol TEXT NOT NULL,     -- 'stargate', 'across', 'hop', 'wormhole'
    bridge_fee_usd  NUMERIC,

    -- Status tracking
    status          TEXT NOT NULL DEFAULT 'pending',
    -- 'pending' -> 'src_confirmed' -> 'bridging' -> 'dst_confirmed' -> 'complete'
    -- or 'failed', 'refunded'

    initiated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at    TIMESTAMPTZ,

    metadata        JSONB DEFAULT '{}'
);
CREATE INDEX idx_bridge_tx_user ON bridge_transactions (user_id, initiated_at DESC);
CREATE INDEX idx_bridge_tx_status ON bridge_transactions (status) WHERE status != 'complete';
```

### 4.4 Portfolio Snapshots Over Time

```sql
-- Periodic snapshots for historical tracking
CREATE TABLE portfolio_snapshots (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL,
    snapshot_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    total_value_usd NUMERIC NOT NULL,

    -- Breakdown by category
    holdings        JSONB NOT NULL,
    -- {
    --   "tokens": [{"symbol": "ETH", "chain": "ethereum", "value_usd": 5000, "pct": 50}],
    --   "defi": [{"protocol": "aave", "type": "lending", "value_usd": 2000, "pct": 20}],
    --   "nfts": {"estimated_value_usd": 1000, "count": 5},
    --   "pending_bridges": {"value_usd": 500}
    -- }

    -- Performance metrics
    change_24h_pct  NUMERIC,
    change_7d_pct   NUMERIC,
    change_30d_pct  NUMERIC
);
CREATE INDEX idx_snapshots_user_time ON portfolio_snapshots (user_id, snapshot_at DESC);

-- For TimescaleDB: convert to hypertable for efficient time-series queries
-- SELECT create_hypertable('portfolio_snapshots', 'snapshot_at');
```

### 4.5 News/Analysis Data

```sql
CREATE TABLE market_news (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    headline        TEXT NOT NULL,
    summary         TEXT,
    source          TEXT NOT NULL,
    url             TEXT,
    impact          TEXT DEFAULT 'medium',   -- 'low', 'medium', 'high', 'critical'

    -- Assets this news relates to
    assets          TEXT[] NOT NULL DEFAULT '{}',
    categories      TEXT[] DEFAULT '{}',     -- 'regulation', 'defi', 'macro', etc.

    -- Sentiment (from LLM analysis)
    sentiment_score NUMERIC,                 -- -1.0 to 1.0
    sentiment_label TEXT,                    -- 'bearish', 'neutral', 'bullish'

    -- Embedding for semantic search (pgvector)
    -- embedding    vector(1536),

    published_at    TIMESTAMPTZ NOT NULL,
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    metadata        JSONB DEFAULT '{}'
);
CREATE INDEX idx_news_assets ON market_news USING GIN (assets);
CREATE INDEX idx_news_published ON market_news (published_at DESC);
CREATE INDEX idx_news_impact ON market_news (impact, published_at DESC);
```

### 4.6 Multi-Chain Indexing Patterns (from CoinDesk Data, SubQuery, Chaingraph)

Production patterns at scale:
- **Address-based hash sharding** across PostgreSQL instances (CoinDesk: 1.42B Bitcoin addresses)
- **Cursor-based pagination** instead of OFFSET (critical at scale)
- **Data de-duplication**: Compute derived fields via stored procedures instead of storing redundantly (Chaingraph pattern)
- **Race condition handling**: Design entities so chain B can record receipt without requiring chain A confirmation (SubQuery multi-chain pattern)
- **Hybrid storage**: PostgreSQL for API-serving queries + BigQuery/ClickHouse for analytics

---

## 5. PostgreSQL JSONB at Scale

### 5.1 When to Use JSONB vs Structured Columns

**Use structured columns when:**
- Field appears in WHERE clauses frequently
- Field needs comparison operators (>, <, BETWEEN)
- Field needs foreign key constraints
- Field needs PostgreSQL statistics for query planning
- Field is stable and present in most rows

**Use JSONB when:**
- Fields vary by entity type (e.g., provider-specific LLM metadata)
- Schema evolves frequently
- Fields are sparse (only present in some rows)
- You need flexible key-value pairs
- You need to store nested/array data that doesn't warrant its own table

**The hybrid model** (production consensus):
```sql
CREATE TABLE orders (
    -- Stable, typed columns for hot query paths
    id          UUID PRIMARY KEY,
    user_id     UUID NOT NULL,
    status      TEXT NOT NULL,
    total       NUMERIC NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL,

    -- JSONB for flexible/evolving/sparse data
    metadata    JSONB NOT NULL DEFAULT '{}'
);
```

> "If you find yourself writing `WHERE data->>'status' = 'active'` in most queries, that status field should be a column."

### 5.2 Indexing Strategies

**GIN indexes** (for containment/existence queries):
```sql
-- Default operator class: supports @>, ?, ?&, ?|
CREATE INDEX idx_meta ON orders USING GIN (metadata);

-- jsonb_path_ops: only supports @>, but 36x smaller index
CREATE INDEX idx_meta ON orders USING GIN (metadata jsonb_path_ops);
```

**Critical misconception**: GIN indexes do NOT accelerate `->>` extraction queries. They only work with containment (`@>`) and existence (`?`) operators.

**Expression indexes** (for specific field queries):
```sql
-- B-tree on extracted JSONB field
CREATE INDEX idx_order_source ON orders ((metadata->>'source'));

-- With type cast for range queries
CREATE INDEX idx_order_total ON orders (((metadata->>'order_total')::numeric));
```

**Partial indexes** (for targeted optimization):
```sql
CREATE INDEX idx_active_orders ON orders (created_at)
    WHERE status = 'active';
```

**Generated columns** (PostgreSQL 12+, for frequently accessed JSONB fields):
```sql
CREATE TABLE events (
    id      UUID PRIMARY KEY,
    data    JSONB NOT NULL,
    -- Extract hot field as a typed, indexable column
    event_type TEXT GENERATED ALWAYS AS (data->>'type') STORED
);
CREATE INDEX idx_event_type ON events (event_type);
```

### 5.3 Performance Benchmarks

**1M rows (500-byte JSONB documents, PostgreSQL 16.3, NVMe SSD):**
- Containment query without GIN index: ~8500ms
- Containment query with GIN index: ~2ms (4250x improvement)
- B-tree expression index: 222ms, 78MB index size
- GIN jsonb_path_ops: 215ms, 2.1MB index size (36x smaller)

**50M rows (up to 1000 concurrent users):**
- SELECT queries: consistently <100ms with both GIN and B-tree indexes
- INSERT queries: consistently <20ms even with indexing
- B-tree expression indexes slightly outperformed GIN for direct field lookups

**Write overhead**: GIN indexes have larger write overhead than B-tree. Frequent updates to large JSONB documents amplify this. Mitigation: batch updates, targeted path updates (`jsonb_set`) rather than full document replacement.

### 5.4 Migration Patterns: JSONB to Structured Columns

**Zero-downtime promotion pattern** (production-tested at hundreds of millions of rows):

1. **Add new column**: `ALTER TABLE t ADD COLUMN status TEXT;` (instant, no rewrite)
2. **Backfill in batches**:
   ```sql
   UPDATE t SET status = metadata->>'status'
   WHERE id IN (SELECT id FROM t WHERE status IS NULL LIMIT 1000);
   -- Repeat until done
   ```
3. **Dual-write**: Application writes to both column and JSONB during transition
4. **Switch reads**: Point queries at the new column
5. **Remove JSONB field**: `UPDATE t SET metadata = metadata - 'status';` (batched)
6. **Drop dual-write**: Application only writes to column

**Alternative: View-based approach** for instant reads before migration completes:
```sql
CREATE VIEW t_view AS
SELECT *, COALESCE(status, metadata->>'status') AS status_resolved FROM t;
```

---

## 6. Event Sourcing for Financial Chat

### 6.1 Is Event Sourcing Appropriate?

**Yes, with caveats.** Chat messages are naturally append-only events. Financial data requires audit trails. Event sourcing is a good fit for:

- **Regulatory compliance**: Full audit trail of every state change
- **Chat history**: Messages are immutable events by nature
- **Portfolio tracking**: Position changes as events enable point-in-time reconstruction
- **Cost tracking**: Every LLM call is an event with token usage

**However**, full event sourcing is overkill for most of the system. The FinTech pattern from production experience:

> "We used event sourcing only in the Transaction-Portfolio Service due to strict compliance requirements. The other services used traditional CRUD."

**The main challenge**: Performance degradation when reconstructing current state from thousands of events.

### 6.2 CQRS + Event Sourcing Architecture

```
Write Path:                          Read Path:
Command → Validate → Store Event     Event Store → Projection → Read DB → Query
              ↓
        Event Store (append-only)
              ↓
        Event Handler
              ↓
        Update Read Model (materialized view)
```

- Write DB: Append-only event log (Kafka topics or PostgreSQL with append-only table)
- Read DB: Materialized projections optimized per query pattern
- Events written in single-row appends (fastest possible DB operation)

### 6.3 Recommended Hybrid for RateXAI

Instead of full event sourcing, use a **pragmatic hybrid**:

```sql
-- Event log for audit/replay (append-only)
CREATE TABLE chat_events (
    id              BIGSERIAL PRIMARY KEY,
    event_type      TEXT NOT NULL,     -- 'message_sent', 'llm_called', 'widget_rendered', etc.
    session_id      TEXT NOT NULL,
    user_id         TEXT NOT NULL,
    conversation_id UUID,

    -- Event payload
    payload         JSONB NOT NULL,

    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_events_session ON chat_events (session_id, created_at);
CREATE INDEX idx_events_conv ON chat_events (conversation_id, created_at);

-- Current state tables (materialized from events, but also directly writable)
-- messages, conversations, positions, etc.
```

This gives you:
- Full audit trail in `chat_events`
- Fast queries against current-state tables
- Ability to replay/reconstruct if needed
- No forced eventual consistency for reads

---

## 7. Schema Evolution Patterns

### 7.1 Extension Tables vs JSONB vs EAV

| Pattern | Storage | Query Perf | Type Safety | Schema Flexibility | Recommended? |
|---------|---------|------------|-------------|-------------------|--------------|
| **Structured columns** | Best | Best | Full DB-level | Requires migration | For stable fields |
| **JSONB column** | Good (3x less than EAV) | Good with indexes | App-level only | Excellent | For variable/evolving fields |
| **Extension tables** | Good | Good with JOINs | Full DB-level | Good per entity type | For typed variants |
| **EAV** | Worst | Worst | None | Unlimited but unmanageable | **Do not use** |

**EAV is universally discouraged in modern PostgreSQL:**
> "EAV database design is considered the worst possible design when it comes to performance."

**JSONB is 3x more storage-efficient than EAV** and supports GIN indexing.

### 7.2 How Stripe Handles Schema Evolution

**Stripe's four-phase online migration strategy:**

1. **Dual-write**: Write to both old and new schemas
2. **Backfill**: Process historical data (via Hadoop/MapReduce for large volumes)
3. **Verify**: Use GitHub's Scientist to read from both and compare results
4. **Cut over**: Switch reads to new schema, remove old writes

**Stripe's open-source tools:**
- **[pg-schema-diff](https://github.com/stripe/pg-schema-diff)**: Go library that computes diffs between PostgreSQL schemas and generates migration SQL with minimal downtime/locks. Warns about hazardous migrations ahead of time.

**Stripe's DocDB (custom MongoDB-based)**:
- 5M+ queries/second across 2000+ shards
- Petabytes of financial data
- Zero-downtime migrations are a core capability

### 7.3 Discord/Slack Message Schema Evolution

**Discord**: Schema changes required migrating from MongoDB to Cassandra to ScyllaDB. The message schema (channel_id + time bucket partitioning) remained conceptually stable, but the underlying storage engine changed entirely.

**Slack**: MySQL with Vitess. Schema evolution handled via standard MySQL migrations. Vitess's distributed nature allows online DDL operations.

### 7.4 Practical Schema Evolution for RateXAI

**Recommended pattern: Stable Core + JSONB Extensions + Generated Columns**

```sql
CREATE TABLE messages (
    -- STABLE CORE (will not change)
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL,
    parent_id       UUID,
    user_id         UUID NOT NULL,
    role            TEXT NOT NULL,
    content         TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- SEMI-STABLE (may add new values but structure won't change)
    provider        TEXT,
    model           TEXT,
    token_count     INTEGER,
    status          TEXT DEFAULT 'complete',

    -- FLEXIBLE EXTENSION (absorbs all future changes)
    metadata        JSONB NOT NULL DEFAULT '{}',

    -- GENERATED from JSONB when fields become "hot" enough
    -- (add these later via ALTER TABLE, no data migration needed)
    -- cost_usd NUMERIC GENERATED ALWAYS AS ((metadata->>'cost_usd')::numeric) STORED
);
```

**Evolution workflow:**
1. New field starts in `metadata` JSONB
2. Monitor query patterns (is it in WHERE clauses? How often?)
3. If field becomes "hot": promote to generated column (zero data migration)
4. If field needs foreign keys or constraints: promote to real column (batch backfill)

### 7.5 Zero-Downtime Migration Tools

| Tool | Approach | Language |
|------|----------|----------|
| **[pg-schema-diff](https://github.com/stripe/pg-schema-diff)** (Stripe) | Diff-based, hazard warnings | Go |
| **[pgroll](https://github.com/xataio/pgroll)** (Xata) | Expand/contract via virtual schemas (views) | Go |
| **[reshape](https://github.com/fabianlindfors/reshape)** | Automatic complex migrations | Rust |

---

## 8. Synthesized Recommendations for RateXAI

### 8.1 Proposed PostgreSQL Schema

Based on the research, here is a production-oriented schema for RateXAI that balances structure, flexibility, and performance:

```sql
-- =====================================================================
-- CONVERSATIONS & MESSAGES (LibreChat-inspired, PostgreSQL-adapted)
-- =====================================================================

CREATE TABLE conversations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         TEXT NOT NULL,
    title           TEXT DEFAULT '',
    context_type    TEXT NOT NULL,          -- 'coin', 'global', 'portfolio', 'execution'
    context_key     TEXT NOT NULL,          -- 'ETH', 'research', 'main', etc.

    -- Summary for context window management
    summary         TEXT,
    summary_tokens  INTEGER,

    is_archived     BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_conv_user ON conversations (user_id, updated_at DESC);
CREATE INDEX idx_conv_context ON conversations (user_id, context_type, context_key);

CREATE TABLE messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    parent_id       UUID REFERENCES messages(id),  -- NULL for first message
    user_id         TEXT NOT NULL,

    role            TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system', 'tool')),
    content         TEXT NOT NULL DEFAULT '',

    -- LLM tracking (stable across all providers)
    provider        TEXT,              -- 'anthropic', 'openai', 'qwen', 'demo'
    model           TEXT,              -- 'claude-sonnet-4-20250514'
    prompt_tokens   INTEGER,
    completion_tokens INTEGER,
    total_tokens    INTEGER,
    cost_usd        NUMERIC(10, 6),
    latency_ms      INTEGER,

    -- Message lifecycle
    status          TEXT NOT NULL DEFAULT 'complete'
                    CHECK (status IN ('created', 'streaming', 'complete', 'error', 'cancelled')),
    error_message   TEXT,

    -- Widget references (which widgets were generated for this message)
    widget_ids      TEXT[] DEFAULT '{}',

    -- Provider-specific and evolving fields
    metadata        JSONB NOT NULL DEFAULT '{}',
    -- {
    --   "finish_reason": "stop",
    --   "tool_calls": [{"name": "get_price", "args": {...}}],
    --   "request_id": "req_abc123",
    --   "cache_read_tokens": 500,
    --   "process_steps": [...],
    --   "sources": ["mcp", "llm"],
    --   "agent_persona": "analyst"
    -- }

    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_msg_conv_created ON messages (conversation_id, created_at);
CREATE INDEX idx_msg_user_created ON messages (user_id, created_at DESC);
CREATE INDEX idx_msg_status ON messages (status) WHERE status NOT IN ('complete', 'error');
CREATE INDEX idx_msg_metadata ON messages USING GIN (metadata jsonb_path_ops);

-- =====================================================================
-- LLM CALL LOG (every LLM invocation, including internal ones)
-- =====================================================================

CREATE TABLE llm_calls (
    id              BIGSERIAL PRIMARY KEY,
    message_id      UUID REFERENCES messages(id),  -- NULL for internal calls (title gen, summary)
    conversation_id UUID,
    user_id         TEXT NOT NULL,
    request_id      TEXT,              -- internal request tracking ID

    provider        TEXT NOT NULL,
    model           TEXT NOT NULL,
    call_type       TEXT DEFAULT 'chat',  -- 'chat', 'title_generation', 'summary', 'embedding'

    prompt_tokens   INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    total_tokens    INTEGER DEFAULT 0,
    cost_usd        NUMERIC(10, 6),
    latency_ms      INTEGER,

    status          TEXT DEFAULT 'ok',    -- 'ok', 'error', 'timeout', 'rate_limited'
    error_message   TEXT,

    -- Request/response hashes for debugging (not full content)
    prompt_hash     TEXT,

    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_llm_calls_user ON llm_calls (user_id, created_at DESC);
CREATE INDEX idx_llm_calls_message ON llm_calls (message_id);
CREATE INDEX idx_llm_calls_model ON llm_calls (provider, model, created_at DESC);

-- =====================================================================
-- WIDGET SNAPSHOTS (persisted widget state for replay)
-- =====================================================================

CREATE TABLE widget_snapshots (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id      UUID REFERENCES messages(id),
    conversation_id UUID NOT NULL,
    user_id         TEXT NOT NULL,

    widget_type     TEXT NOT NULL,      -- 'MARKET_MOOD', 'WHALE_TRACKER', 'TRADE_PLAN', etc.
    asset           TEXT,

    -- Structured widget data (matches Pydantic model)
    data            JSONB NOT NULL,

    -- Rendered HTML (for fast replay without re-rendering)
    html_cache      TEXT,

    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_widgets_conv ON widget_snapshots (conversation_id, created_at);
CREATE INDEX idx_widgets_type ON widget_snapshots (widget_type, asset);

-- =====================================================================
-- PORTFOLIO & POSITIONS (for DeFi/crypto integration)
-- =====================================================================

CREATE TABLE user_wallets (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         TEXT NOT NULL,
    address         TEXT NOT NULL,
    chain           TEXT NOT NULL,
    label           TEXT DEFAULT '',
    is_primary      BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (address, chain)
);

CREATE TABLE portfolio_snapshots (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         TEXT NOT NULL,
    snapshot_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    total_value_usd NUMERIC NOT NULL,
    holdings        JSONB NOT NULL,     -- full breakdown
    change_24h_pct  NUMERIC,
    change_7d_pct   NUMERIC
);
CREATE INDEX idx_portfolio_user_time ON portfolio_snapshots (user_id, snapshot_at DESC);

CREATE TABLE trade_plans (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    plan_id         TEXT NOT NULL UNIQUE,
    user_id         TEXT NOT NULL,
    conversation_id UUID REFERENCES conversations(id),
    message_id      UUID REFERENCES messages(id),

    asset           TEXT NOT NULL,
    side            TEXT NOT NULL,
    timeframe       TEXT,

    -- Core plan data
    plan_data       JSONB NOT NULL,     -- full TradePlan Pydantic model serialized

    -- Status tracking
    status          TEXT DEFAULT 'proposed',  -- 'proposed', 'accepted', 'executing', 'completed', 'cancelled'

    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_trade_plans_user ON trade_plans (user_id, created_at DESC);
CREATE INDEX idx_trade_plans_status ON trade_plans (status) WHERE status NOT IN ('completed', 'cancelled');

-- =====================================================================
-- AUDIT / EVENT LOG (lightweight event sourcing for compliance)
-- =====================================================================

CREATE TABLE audit_events (
    id              BIGSERIAL PRIMARY KEY,
    event_type      TEXT NOT NULL,
    user_id         TEXT NOT NULL,
    session_id      TEXT,
    conversation_id UUID,
    entity_type     TEXT,              -- 'message', 'trade_plan', 'position', etc.
    entity_id       TEXT,

    payload         JSONB NOT NULL DEFAULT '{}',

    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_audit_user ON audit_events (user_id, created_at DESC);
CREATE INDEX idx_audit_conv ON audit_events (conversation_id, created_at)
    WHERE conversation_id IS NOT NULL;
CREATE INDEX idx_audit_type ON audit_events (event_type, created_at DESC);

-- Partition by month for efficient retention management
-- CREATE TABLE audit_events (...) PARTITION BY RANGE (created_at);
-- CREATE TABLE audit_events_2026_03 PARTITION OF audit_events
--     FOR VALUES FROM ('2026-03-01') TO ('2026-04-01');
```

### 8.2 Key Design Decisions Explained

| Decision | Rationale | Source/Evidence |
|----------|-----------|-----------------|
| UUID primary keys | Distributed generation without coordination | Industry standard for multi-service architectures |
| `parent_id` on messages | Enables branching/editing (DAG structure) | LibreChat's tree-based message model |
| Hybrid columns + JSONB | Stable fields queryable, evolving fields flexible | PostgreSQL JSONB consensus across all sources |
| `metadata JSONB` on messages | Provider-specific fields change with each LLM update | LibreChat's endpoint-specific fields pattern |
| Separate `llm_calls` table | Every LLM invocation logged, including internal ones | LibreChat Transaction model + Bloomberg audit requirements |
| `widget_snapshots` table | Widgets are first-class entities tied to messages | RateXAI's widget-heavy architecture |
| `audit_events` append-only | Compliance + debugging without full event sourcing overhead | FinTech hybrid pattern |
| GIN `jsonb_path_ops` indexes | 36x smaller than default GIN, sufficient for containment queries | Benchmarks at 50M rows |
| Partial indexes on status | Most rows are 'complete', only index active states | PostgreSQL best practice for skewed distributions |
| `portfolio_snapshots` with JSONB holdings | Holdings structure varies, time-series nature | CoinDesk/DeFi tracker patterns |
| `trade_plans` linking to conversations | Trade plans are generated in chat context | RateXAI's existing TradePlan model |

### 8.3 Schema Evolution Strategy

1. **New fields start in JSONB** `metadata` column
2. **Monitor with queries**: `SELECT metadata->>'new_field', count(*) FROM messages GROUP BY 1;`
3. **Promote when hot**: Add as generated column or real column with batch backfill
4. **Use pg-schema-diff** for migration safety and hazard detection
5. **Partition audit_events** by month for retention management

### 8.4 Migration Path from Current State

Current RateXAI has:
- `chat_history` table (exists but never written to)
- `chat_credit_ledger` (working, in PostgreSQL)
- All other state in Redis/memory

**Phase 1**: Wire up message persistence (conversations + messages tables)
**Phase 2**: Add LLM call logging (llm_calls table)
**Phase 3**: Persist widget snapshots (widget_snapshots table)
**Phase 4**: Add audit events and portfolio snapshots
**Phase 5**: Add DeFi wallet/position tracking when needed

---

## Sources

### Trading/Financial Chat Platforms
- [TradingView Save/Load Backend](https://github.com/tradingview/saveload_backend)
- [Bloomberg System Design Guide](https://www.systemdesignhandbook.com/guides/bloomberg-system-design-interview/)
- [Bloomberg Instant Bloomberg](https://www.bloomberg.com/professional/products/bloomberg-terminal/collaboration-tools/instant-bloomberg/)
- [eToro CopyTrader](https://www.etoro.com/en-us/copytrader/how-it-works/)

### AI Chat Platforms
- [LibreChat Database Models](https://deepwiki.com/danny-avila/LibreChat/7.1-database-models)
- [LibreChat Conversation Management](https://deepwiki.com/danny-avila/LibreChat/7.2-authentication-service)
- [Supabase Natural DB](https://supabase.com/blog/natural-db)

### Message Storage at Scale
- [Discord: Billions to Trillions](https://discord.com/blog/how-discord-stores-trillions-of-messages)
- [Slack System Design (10B+ Messages)](https://singhajit.com/slack-system-design/)
- [SQL vs NoSQL: Slack and Discord](https://garychang.org/2023/10/19/SQL-vs-NoSQL-How-Slack-and-Discord-store-trillions-of-messages.html)

### PostgreSQL JSONB
- [Crunchy Data: Indexing JSONB](https://www.crunchydata.com/blog/indexing-jsonb-in-postgres)
- [PostgreSQL JSONB Performance Guide](https://www.sitepoint.com/postgresql-jsonb-query-performance-indexing/)
- [JSONB Benchmarks at 50M Rows](https://chalindu.medium.com/comprehensive-performance-testing-of-postgresql-with-jsonb-data-1-to-1000-concurrency-with-data-up-636029d8e9d4)
- [PostgreSQL JSONB Semi-Structured Data](https://www.architecture-weekly.com/p/postgresql-jsonb-powerful-storage)
- [Zero-Downtime JSONB Migration](https://medium.com/@shinyjai2011/zero-downtime-postgresql-jsonb-migration-a-practical-guide-for-scalable-schema-evolution-9f74124ef4a1)
- [Replacing EAV with JSONB](https://coussej.github.io/2016/01/14/Replacing-EAV-with-JSONB-in-PostgreSQL/)
- [PostgreSQL JSONB Indexing Limitations](https://dev.to/mongodb/postgresql-jsonb-indexing-limitations-with-b-tree-and-gin-3851)

### Schema Evolution & Migrations
- [Stripe: Online Migrations at Scale](https://stripe.com/blog/online-migrations)
- [Stripe: Zero-Downtime Data Migrations](https://stripe.com/blog/how-stripes-document-databases-supported-99.999-uptime-with-zero-downtime-data-migrations)
- [Stripe pg-schema-diff](https://github.com/stripe/pg-schema-diff)
- [pgroll: Zero-Downtime Migrations](https://github.com/xataio/pgroll)
- [Cybertec: Don't Use EAV](https://www.cybertec-postgresql.com/en/entity-attribute-value-eav-design-in-postgresql-dont-do-it/)

### DeFi/Crypto Data
- [CoinDesk: Scaling Transaction Indexing with PostgreSQL](https://data.coindesk.com/blogs/on-chain-series-viii-scaling-transaction-indexing-with-postgresql-and-hybrid-storage-architecture)
- [NBXplorer PostgreSQL Schema](https://github.com/dgarage/NBXplorer/blob/master/docs/Postgres-Schema.md)
- [SubQuery Multi-Chain Indexing](https://academy.subquery.network/indexer/build/multi-chain.html)
- [Blockchain in PostgreSQL](https://grisha.org/blog/2017/12/15/blockchain-and-postgres/)

### Event Sourcing & CQRS
- [CQRS Pattern (Microsoft)](https://learn.microsoft.com/en-us/azure/architecture/patterns/cqrs)
- [Event Sourcing, CQRS in FinTech](https://dev.to/lukasniessen/event-sourcing-cqrs-and-micro-services-real-fintech-example-from-my-consulting-career-1j9b)
- [CQRS and Event Sourcing Database Architecture](https://www.upsolver.com/blog/cqrs-event-sourcing-build-database-architecture)
- [Confluent: CQRS in Event Sourcing](https://developer.confluent.io/courses/event-sourcing/cqrs/)

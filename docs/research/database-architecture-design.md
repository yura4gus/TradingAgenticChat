# Database Architecture Design: RateXAI Financial Chat Platform

> **Date:** 2026-03-12 | **Status:** Final research + recommendation (v2 — data pipeline layer added)
> **Context:** Evolving financial AI chat with 5-10+ LLM providers, DeFi/wallet integration, knowledge graphs, Iceberg/Spark/Kafka data infrastructure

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
Phase 1 (NOW):      PostgreSQL (chat/state) + Redis (sessions, cache, locks)
Phase 2 (Pipeline): + Kafka Connect sink → PostgreSQL (market data, metrics)
                    + Redis hot cache for real-time prices via Kafka Streams
Phase 3 (Graphiti): + Neo4j (episodic memory, knowledge graph)
Phase 4 (Scale):    + TimescaleDB extension (analytics, no new DB)
```

### Full System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    RateXAI Data Platform                     │
│                                                             │
│  Iceberg (Data Lake)          Spark (Processing)            │
│  ├─ OHLCV history             ├─ TA indicator computation   │
│  ├─ On-chain archives         ├─ Pattern detection (batch)  │
│  ├─ Social/news archives      ├─ Holder analysis            │
│  ├─ Holder snapshots          ├─ LLM-ready summary gen      │
│  └─ Blogger/influencer data   └─ Backtesting                │
│                                                             │
│                    Kafka (Streaming Hub)                     │
│  ├─ market.prices.*           ├─ social.trends.*            │
│  ├─ market.ohlcv.*            ├─ social.news.*              │
│  ├─ market.orderbook.*        ├─ social.influencers.*       │
│  ├─ onchain.transactions.*    ├─ ta.indicators.*            │
│  ├─ onchain.holders.*         ├─ ta.patterns.*              │
│  ├─ onchain.whale.*           ├─ ta.levels.*                │
│  ├─ execution.orders.*        ├─ chat.events.*              │
│  └─ execution.positions.*     └─ chat.llm_usage.*           │
└────────────────┬────────────────────────────────────────────┘
                 │
    ┌────────────┼────────────────────┐
    │            │                    │
    ▼            ▼                    ▼
┌────────┐ ┌─────────┐        ┌──────────────┐
│ Redis  │ │PostgreSQL│        │ Chat Service │
│(hot)   │ │(warm)    │        │              │
│        │ │          │◄───────┤ MCP Providers│
│Prices  │ │Summaries │        │ LLM Pipeline │
│OB ticks│ │Metrics   │        │ Agents       │
│Sessions│ │Messages  │        │ Widgets      │
│Locks   │ │LLM logs  │        └──────┬───────┘
└────────┘ │Snapshots │               │
           └──────────┘               ▼
                                ┌──────────┐
                                │  Neo4j   │
                                │(planned) │
                                │Episodic  │
                                │Memory    │
                                └──────────┘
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

### 3.9 LLM-Ready Summaries (Spark → PostgreSQL)

```sql
CREATE TABLE llm_summaries (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    asset           TEXT NOT NULL,
    summary_type    TEXT NOT NULL,                 -- "technical", "onchain", "social",
                                                   -- "holders", "influencers", "news",
                                                   -- "liquidity", "patterns"
    timeframe       TEXT DEFAULT '',               -- "1h", "4h", "1d", "7d"

    -- Pre-computed LLM-ready content
    summary_text    TEXT NOT NULL,                  -- Prose summary (~100-200 tokens)
    structured_data JSONB DEFAULT '{}',            -- Structured metrics for widget generation
    key_metrics     JSONB DEFAULT '{}',            -- Top-level numbers: {price, change_24h, volume, etc.}

    -- Source tracking
    data_source     TEXT DEFAULT '',               -- "spark_batch", "kafka_stream", "mcp_live"
    source_topics   TEXT[] DEFAULT '{}',           -- Kafka topics that fed this summary
    data_freshness  TEXT DEFAULT 'unknown',        -- "real-time", "5m", "1h", "daily"
    records_analyzed INTEGER DEFAULT 0,            -- How many raw records went into this

    -- Validity
    valid_from      TIMESTAMPTZ DEFAULT NOW(),
    valid_until     TIMESTAMPTZ,                   -- NULL = until replaced
    is_current      BOOLEAN DEFAULT TRUE,          -- Fast filter for latest

    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_summary_current ON llm_summaries(asset, summary_type, is_current)
    WHERE is_current = TRUE;
CREATE INDEX idx_summary_type ON llm_summaries(summary_type, asset, created_at DESC);
```

**Why this table is critical:**

A structured TA summary is ~100 tokens. Raw OHLCV candles for the same period = ~15,000 tokens. Pre-computing "LLM-ready" summaries via Spark batch jobs saves 99% of context window budget.

**Summary types and what they contain:**

| `summary_type` | Source | Freshness | `summary_text` example |
|----------------|--------|-----------|----------------------|
| `technical` | Spark → OHLCV | hourly | "BTC on 4H: RSI 62 rising, MACD bullish cross 2h ago, price testing 52,400 resistance (3 touches). EMA20 at 51,800 acting as dynamic support." |
| `onchain` | Kafka → on-chain | 5min | "BTC net exchange outflow: -2,340 BTC in 24h (bullish). Whale wallets (>1000 BTC) accumulated 1,200 BTC. Active addresses up 12% WoW." |
| `social` | Spark → social APIs | hourly | "BTC social sentiment: 72/100 (greed zone). Trending topics: ETF flows, halving. Crypto Twitter mentions up 34% in 24h." |
| `holders` | Spark → on-chain | daily | "BTC holder distribution: Top 100 wallets hold 15.3% supply (-0.2% WoW). Retail wallets (<1 BTC) increased 0.8% MoM." |
| `influencers` | Spark → social | 4h | "Top 5 influencer calls on BTC: 3 bullish (targets 55k-58k), 1 neutral, 1 bearish (retest 48k). Average follower-weighted sentiment: 68/100." |
| `news` | Kafka → news APIs | 15min | "Key BTC news (24h): SEC ETF approval volume record ($2.1B), MicroStrategy bought 5,000 BTC, Binance reserve proof updated." |
| `liquidity` | Kafka → DEX/CEX | 5min | "BTC liquidity: Binance spot bid depth $45M within 2%. Liquidation clusters: $51,200 (shorts, $120M), $53,800 (longs, $85M)." |
| `patterns` | Spark → TA engine | hourly | "BTC patterns detected: Ascending triangle on 4H (68% bullish probability), Bull flag on 1H (forming, needs breakout above 52,600)." |

### 3.10 Technical Analysis Data (Spark → PostgreSQL)

```sql
CREATE TABLE ta_indicators (
    id              BIGSERIAL PRIMARY KEY,
    asset           TEXT NOT NULL,
    timeframe       TEXT NOT NULL,                 -- "1m", "5m", "15m", "1h", "4h", "1d"

    -- Core indicators (strict columns — queried frequently)
    price           NUMERIC(18,8) NOT NULL,
    rsi             NUMERIC(8,4),
    macd            NUMERIC(18,8),
    macd_signal     NUMERIC(18,8),
    macd_histogram  NUMERIC(18,8),
    ema_20          NUMERIC(18,8),
    ema_50          NUMERIC(18,8),
    ema_200         NUMERIC(18,8),
    bb_upper        NUMERIC(18,8),                -- Bollinger Band
    bb_lower        NUMERIC(18,8),
    atr             NUMERIC(18,8),                -- Average True Range
    volume          NUMERIC(24,8),
    volume_sma_20   NUMERIC(24,8),

    -- Additional indicators (JSONB — varies by strategy)
    extra_indicators JSONB DEFAULT '{}',          -- {stoch_rsi, adx, obv, vwap, ichimoku, etc.}

    -- Signals
    overall_signal  TEXT DEFAULT 'neutral',        -- strong_buy|buy|neutral|sell|strong_sell
    buy_signals     INTEGER DEFAULT 0,
    sell_signals    INTEGER DEFAULT 0,

    computed_at     TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_ta_asset_tf ON ta_indicators(asset, timeframe, computed_at DESC);

-- Partition by timeframe for efficient queries
-- (or use TimescaleDB hypertable when volume warrants it)
```

### 3.11 Detected Patterns (Spark TA Engine → PostgreSQL)

```sql
CREATE TABLE ta_patterns (
    id              BIGSERIAL PRIMARY KEY,
    asset           TEXT NOT NULL,
    timeframe       TEXT NOT NULL,

    -- Pattern info
    pattern_name    TEXT NOT NULL,                 -- "ascending_triangle", "head_shoulders",
                                                   -- "bull_flag", "double_bottom", etc.
    pattern_type    TEXT NOT NULL,                 -- "bullish", "bearish", "neutral"
    confidence      NUMERIC(5,2),                 -- 0-100 (algorithmic confidence)
    probability     NUMERIC(5,2),                 -- Historical success rate

    -- Price context
    formation_start TIMESTAMPTZ,
    formation_end   TIMESTAMPTZ,
    key_price       NUMERIC(18,8),                -- Breakout/breakdown level
    target_price    NUMERIC(18,8),                -- Projected target
    stop_price      NUMERIC(18,8),                -- Invalidation level

    -- Status
    status          TEXT DEFAULT 'forming',        -- forming, confirmed, invalidated, completed
    outcome         TEXT,                          -- hit_target, stopped_out, expired

    -- Source
    detected_by     TEXT DEFAULT 'spark',          -- "spark", "llm", "manual"
    detection_data  JSONB DEFAULT '{}',            -- Raw detection parameters

    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_pattern_asset ON ta_patterns(asset, status, created_at DESC);
CREATE INDEX idx_pattern_type ON ta_patterns(pattern_type, asset);
```

### 3.12 Support/Resistance Levels (Computed)

```sql
CREATE TABLE price_levels (
    id              BIGSERIAL PRIMARY KEY,
    asset           TEXT NOT NULL,
    timeframe       TEXT NOT NULL,

    price           NUMERIC(18,8) NOT NULL,
    level_type      TEXT NOT NULL,                 -- "support", "resistance", "pivot"
    strength        INTEGER DEFAULT 1,             -- 1-5 (touch count based)
    touches         INTEGER DEFAULT 1,
    source          TEXT DEFAULT 'algorithmic',    -- "algorithmic", "fibonacci", "volume_profile",
                                                   -- "psychological", "liquidation_cluster"

    -- Validity
    first_seen      TIMESTAMPTZ DEFAULT NOW(),
    last_tested     TIMESTAMPTZ,
    is_active       BOOLEAN DEFAULT TRUE,
    broken_at       TIMESTAMPTZ,

    metadata        JSONB DEFAULT '{}',            -- {fib_level, volume_node_size, etc.}

    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_levels_active ON price_levels(asset, is_active, price)
    WHERE is_active = TRUE;
```

---

## 4. Data Pipeline Integration (Kafka → Chat Service)

### 4.1 Design Principle: Chat Service NEVER Consumes Kafka Directly

```
WRONG:  Kafka → Chat Service (Kafka consumer)
RIGHT:  Kafka → Redis/PostgreSQL → MCP Providers → LLM
```

**Why:** The chat service is a request-driven WebSocket application. Adding a Kafka consumer makes it stateful, complicates scaling, and mixes concerns. Instead:

- **Kafka Streams** or **Kafka Connect JDBC Sink** writes to Redis/PostgreSQL
- **MCP providers** read from Redis/PostgreSQL on-demand per LLM request
- **Chat service publishes** to Kafka for analytics (user queries, AI responses, LLM usage)

### 4.2 Data Freshness Tiers

| Tier | Latency | Source → Destination | Data Types | Access Pattern |
|------|---------|---------------------|------------|---------------|
| **T1 Real-time** | < 1s | Kafka Streams → Redis | Price ticks, order book, liquidations | Redis GET by key |
| **T2 Near-RT** | 1-60s | Kafka Connect → PostgreSQL | News events, social sentiment, funding rates | SQL query |
| **T3 Batch** | hourly/daily | Spark → Iceberg → PostgreSQL | TA indicators, patterns, holder analysis, influencer scores | SQL via `llm_summaries` |

### 4.3 Kafka Topics for Chat Integration (~25 topics)

```
# Market data (T1: real-time → Redis)
market.prices.{asset}              # Price ticks
market.orderbook.{asset}           # Order book snapshots
market.liquidations.{asset}        # Liquidation events

# Market data (T2: near-RT → PostgreSQL)
market.ohlcv.{asset}.{timeframe}   # Aggregated candles
market.funding.{asset}             # Funding rates

# On-chain (T2-T3)
onchain.transactions.{chain}       # Significant transactions
onchain.holders.{asset}            # Holder distribution changes
onchain.whale.{asset}              # Whale movement alerts
onchain.defi.{protocol}            # DeFi position changes

# Social & News (T2)
social.sentiment.{asset}           # Aggregated sentiment scores
social.news.{asset}                # News events
social.trends.global               # Trending topics
social.influencers.{asset}         # Influencer activity

# Technical Analysis (T3: Spark → PostgreSQL)
ta.indicators.{asset}.{timeframe}  # Computed indicators
ta.patterns.{asset}                # Detected chart patterns
ta.levels.{asset}                  # Support/resistance levels

# Execution (T1: → Financial Layer → Chat)
execution.orders.{user_id}         # Order fills, cancels
execution.positions.{user_id}      # Position updates

# Chat (published BY chat service)
chat.events.messages               # User queries + AI responses (for analytics)
chat.events.llm_usage              # LLM call metrics
chat.events.tool_calls             # MCP tool usage
```

**Schema Registry:** Use Protobuf with Confluent Schema Registry for all topics (not Avro — better backward compatibility, smaller payloads for financial data).

### 4.4 How MCP Providers Consume Data

Current MCP providers (`mcp_bus/`) call external HTTP APIs. With the Kafka pipeline, they shift to reading pre-computed data:

```python
# BEFORE: MCP provider calls external API
class TechnicalProvider:
    async def get_indicators(self, asset, timeframe):
        response = await self._http.get(f"{MARKET_DATA_URL}/indicators/{asset}")
        return parse_indicators(response)

# AFTER: MCP provider reads from PostgreSQL/Redis
class TechnicalProvider:
    async def get_indicators(self, asset, timeframe):
        # T1: Real-time price from Redis (written by Kafka Streams)
        price = await redis.get(f"price:{asset}")

        # T3: Pre-computed indicators from PostgreSQL (written by Spark via Kafka Connect)
        row = await db.fetchrow("""
            SELECT * FROM ta_indicators
            WHERE asset = $1 AND timeframe = $2
            ORDER BY computed_at DESC LIMIT 1
        """, asset, timeframe)

        # T3: Pre-computed LLM summary from PostgreSQL
        summary = await db.fetchrow("""
            SELECT summary_text, structured_data FROM llm_summaries
            WHERE asset = $1 AND summary_type = 'technical'
            AND is_current = TRUE
        """, asset)

        return IndicatorsCard.from_db(price, row, summary)
```

### 4.5 LLM Context Assembly (Token Budget Management)

**Problem:** Raw data is too large for LLM context. 100 candles × 6 fields = ~600 numbers = ~2,400 tokens. Full on-chain data = ~5,000 tokens. Social data = ~3,000 tokens. Total exceeds most context budgets.

**Solution:** Tiered retrieval with pre-computed summaries.

```python
async def build_llm_context(asset: str, user_id: str, token_budget: int = 8000) -> str:
    """Assemble LLM context within token budget."""
    context_parts = []
    tokens_used = 0

    # ALWAYS included (~500 tokens)
    profile = await db.load_profile(user_id)
    context_parts.append(format_profile(profile))
    tokens_used += 500

    # ALWAYS included: LLM-ready summaries (~100 tokens each)
    for summary_type in ["technical", "onchain", "social", "news"]:
        summary = await get_current_summary(asset, summary_type)
        if summary:
            context_parts.append(summary.summary_text)
            tokens_used += 120

    # IF budget allows: detailed indicators (~300 tokens)
    if tokens_used + 300 < token_budget:
        indicators = await get_latest_indicators(asset, "4h")
        context_parts.append(format_indicators_prose(indicators))
        tokens_used += 300

    # IF budget allows: detected patterns (~200 tokens)
    if tokens_used + 200 < token_budget:
        patterns = await get_active_patterns(asset)
        context_parts.append(format_patterns_prose(patterns))
        tokens_used += 200

    # IF budget allows: S/R levels (~150 tokens)
    if tokens_used + 150 < token_budget:
        levels = await get_active_levels(asset)
        context_parts.append(format_levels_prose(levels))
        tokens_used += 150

    # IF budget allows: wallet/portfolio (~200 tokens)
    if tokens_used + 200 < token_budget:
        wallet = await get_latest_wallet(user_id)
        if wallet:
            context_parts.append(format_wallet_prose(wallet))
            tokens_used += 200

    # IF budget allows: influencer signals (~150 tokens)
    if tokens_used + 150 < token_budget:
        influencers = await get_current_summary(asset, "influencers")
        if influencers:
            context_parts.append(influencers.summary_text)
            tokens_used += 150

    return "\n\n".join(context_parts)
```

### 4.6 Pattern Recognition: Hybrid Architecture

**Principle:** Spark detects patterns deterministically. LLM interprets confluence.

```
Spark (Batch, hourly):
  ├─ OHLCV → Compute RSI, MACD, EMA, BB, ATR, OBV, VWAP
  ├─ Swing high/low detection → S/R levels
  ├─ Candlestick pattern recognition (hammer, engulfing, doji, etc.)
  ├─ Chart pattern detection (triangles, flags, H&S, double top/bottom)
  ├─ Volume profile analysis → key price nodes
  └─ Write results to: ta_indicators, ta_patterns, price_levels tables

LLM (On-demand, per request):
  ├─ Reads pre-computed indicators + patterns + levels from PostgreSQL
  ├─ Analyzes CONFLUENCE (multiple signals agreeing)
  ├─ Generates natural language interpretation
  ├─ Evaluates against user's trading style and risk profile
  └─ Produces: widget data + text analysis + trade setup recommendation
```

**Why NOT let LLM compute from raw OHLCV:**
- LLM hallucinates numerical computations (RSI, MACD values are unreliable)
- 100 candles = 2,400 tokens wasted on data that could be 100-token summary
- Deterministic algorithms are faster, cheaper, and reproducible
- LLM adds value in interpretation, not computation

### 4.7 Chat Service → Kafka (Publishing)

The chat service publishes events TO Kafka for analytics and audit:

```python
# After each user message + AI response
await kafka_producer.send("chat.events.messages", {
    "conversation_id": conversation_id,
    "user_id": user_id,
    "asset": asset,
    "message_role": "user",
    "message_length": len(text),
    "command_type": resolved_command,
    "timestamp": now_iso()
})

# After each LLM call
await kafka_producer.send("chat.events.llm_usage", {
    "provider": provider,
    "model": model,
    "prompt_tokens": usage.prompt_tokens,
    "completion_tokens": usage.completion_tokens,
    "latency_ms": latency,
    "context": "message",  # or "widget_data", "summary"
    "timestamp": now_iso()
})
```

These topics feed Spark analytics jobs for dashboard/reporting. The chat service does NOT need to read them back.

### 4.8 MCP Tool Catalog for LLM

The LLM needs to know what data is available and how to request it. Define a tool catalog in the system prompt:

```python
TOOL_CATALOG = [
    {
        "name": "get_technical_analysis",
        "description": "Get computed technical indicators and detected chart patterns",
        "freshness": "hourly (Spark batch)",
        "latency": "< 50ms (PostgreSQL)",
        "params": {"asset": "str", "timeframe": "str"}
    },
    {
        "name": "get_price_levels",
        "description": "Get active support/resistance levels with touch counts",
        "freshness": "hourly (Spark batch)",
        "latency": "< 50ms",
        "params": {"asset": "str"}
    },
    {
        "name": "get_realtime_price",
        "description": "Get current price and 24h change",
        "freshness": "real-time (< 1s via Kafka → Redis)",
        "latency": "< 5ms (Redis)",
        "params": {"asset": "str"}
    },
    {
        "name": "get_holder_analysis",
        "description": "Get holder distribution, whale movements, supply breakdown",
        "freshness": "daily (Spark batch from Iceberg)",
        "latency": "< 50ms",
        "params": {"asset": "str"}
    },
    {
        "name": "get_social_sentiment",
        "description": "Get social media sentiment, trending topics, influencer signals",
        "freshness": "hourly (Spark batch)",
        "latency": "< 50ms",
        "params": {"asset": "str"}
    },
    {
        "name": "get_news_events",
        "description": "Get recent news events and catalysts",
        "freshness": "15min (Kafka → PostgreSQL)",
        "latency": "< 50ms",
        "params": {"asset": "str", "hours": "int"}
    },
    {
        "name": "get_liquidity_map",
        "description": "Get order book depth, liquidation clusters, DEX liquidity",
        "freshness": "5min (Kafka → Redis/PostgreSQL)",
        "latency": "< 20ms",
        "params": {"asset": "str"}
    },
    {
        "name": "get_wallet_state",
        "description": "Get user's wallet balances, DeFi positions, portfolio value",
        "freshness": "on-demand (blockchain query)",
        "latency": "< 2s",
        "params": {"user_id": "str", "chain": "str?"}
    },
    {
        "name": "query_iceberg",
        "description": "Run analytical query on historical data lake (OHLCV history, on-chain archives). Use for deep dives only.",
        "freshness": "historical (Iceberg via Spark SQL)",
        "latency": "2-10s",
        "params": {"query": "str", "asset": "str", "date_range": "str"}
    }
]
```

**Freshness and latency metadata** helps the LLM pick the fastest path and set user expectations.

### 4.9 Build Order for Data Pipeline Integration

| Phase | What | How |
|-------|------|-----|
| **Phase 1** (now) | Redis hot cache for prices | Kafka Streams app writes `price:{asset}` to Redis with 2-5s TTL |
| **Phase 1** (now) | `llm_summaries` table | Spark batch jobs compute and write summaries hourly |
| **Phase 2** | Kafka Connect JDBC Sink | Sink news, sentiment, indicators to PostgreSQL tables |
| **Phase 2** | `ta_indicators` + `ta_patterns` + `price_levels` tables | Spark TA engine writes computed results |
| **Phase 3** | MCP providers read from PG/Redis | Replace HTTP API calls with local DB reads |
| **Phase 3** | Chat → Kafka publishing | Chat service publishes events for analytics |
| **Phase 4** | Neo4j episodic memory | Trade outcomes, user preference patterns |
| **Phase 4** | Iceberg deep-dive tool | LLM can query historical data lake via Spark SQL |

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

### 4.4 Data Pipeline Queries (new tables)

```sql
-- Get current LLM-ready summary for asset (most common, <5ms)
SELECT summary_text, structured_data, key_metrics, data_freshness
FROM llm_summaries
WHERE asset = $1 AND summary_type = $2 AND is_current = TRUE;

-- Get latest indicators
SELECT * FROM ta_indicators
WHERE asset = $1 AND timeframe = $2
ORDER BY computed_at DESC LIMIT 1;

-- Get active patterns
SELECT pattern_name, pattern_type, confidence, probability,
       key_price, target_price, stop_price, status
FROM ta_patterns
WHERE asset = $1 AND status IN ('forming', 'confirmed')
ORDER BY confidence DESC;

-- Get active S/R levels
SELECT price, level_type, strength, touches, source
FROM price_levels
WHERE asset = $1 AND is_active = TRUE
ORDER BY ABS(price - $2) ASC  -- $2 = current price, nearest first
LIMIT 10;

-- Historical pattern performance (for backtesting context)
SELECT pattern_name, pattern_type,
       COUNT(*) as total,
       COUNT(*) FILTER (WHERE outcome = 'hit_target') as winners,
       ROUND(100.0 * COUNT(*) FILTER (WHERE outcome = 'hit_target') / COUNT(*), 1) as win_rate
FROM ta_patterns
WHERE asset = $1 AND status = 'completed'
GROUP BY pattern_name, pattern_type
ORDER BY win_rate DESC;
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
| **P1** | `llm_summaries` | Pre-computed data for LLM context (Spark → PG) |
| **P1** | `context_snapshots` | Audit trail for AI decisions |
| **P1** | `tool_calls` | MCP provider observability |
| **P1** | `user_profiles` (updated) | Replace JSONB blob with structured fields |
| **P2** | `ta_indicators` | Computed TA data from Spark |
| **P2** | `ta_patterns` | Detected chart patterns from Spark |
| **P2** | `price_levels` | S/R levels (algorithmic + volume profile) |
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

### RateXAI Data Pipeline (Iceberg + Spark + Kafka)
- **Iceberg** stores raw data (OHLCV history, on-chain archives, social data, influencer data)
- **Spark** processes and computes (TA indicators, patterns, holder analysis, LLM summaries)
- **Kafka** streams real-time data (prices, news, transactions, execution events)
- **Chat service reads** from PostgreSQL/Redis (never directly from Kafka)
- **Chat service publishes** to Kafka for analytics (`chat.events.*` topics)
- **Protobuf + Schema Registry** for all Kafka topic schemas
- **MCP providers** are the abstraction layer between data pipeline and LLM

### Data Flow Summary
```
Iceberg → Spark (batch) → Kafka → Kafka Connect JDBC Sink → PostgreSQL → MCP → LLM
Kafka (real-time) → Kafka Streams → Redis → MCP → LLM
Chat Service → Kafka (chat.events.*) → Spark (analytics) → Iceberg (archive)
```

# Agent Entity Architecture — Full Specification

> **Date:** 2026-03-14 | **Status:** Design complete
> **Context:** Entity-based agent model (не prompt-based) для universal financial AI platform

---

## Архитектурный принцип

**Агент — это отдельная сущность (entity), а не prompt.**

Агент имеет: identity, role, rank, score, owner, permissions, configuration, memory, tool access, wallet access, task schedule, state, versioning, history, economics, social signals, marketplace profile, lineage.

---

## 1. Agent Identity & Profile

### agents (master table)

```sql
CREATE TABLE agents (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Identity
    agent_id            TEXT UNIQUE NOT NULL,             -- human-readable ID
    name                TEXT NOT NULL,
    slug                TEXT UNIQUE NOT NULL,             -- URL-safe: "alpha-trader-v2"
    title               TEXT DEFAULT '',                  -- "Senior Trading Analyst"
    description         TEXT DEFAULT '',
    avatar_url          TEXT DEFAULT '',
    cover_url           TEXT DEFAULT '',

    -- Type & classification
    agent_type          TEXT NOT NULL DEFAULT 'assistant', -- assistant, analyst, trader,
                                                          -- researcher, risk, portfolio,
                                                          -- digest, alert, execution, system
    category            TEXT DEFAULT 'general',            -- trading, research, risk, portfolio,
                                                          -- social, execution, utility
    subtype             TEXT DEFAULT '',                   -- e.g. "swing_trader", "whale_tracker"

    -- Status
    status              TEXT DEFAULT 'active',             -- draft, active, paused, disabled,
                                                          -- archived, deprecated
    visibility          TEXT DEFAULT 'private',            -- private, team, public, enterprise, system

    -- Ownership
    owner_user_id       UUID REFERENCES users(id),
    owner_org_id        UUID,                             -- future: organization ownership
    created_by          UUID REFERENCES users(id),

    -- Hierarchy
    parent_agent_id     UUID REFERENCES agents(id),       -- parent agent
    boss_agent_id       UUID REFERENCES agents(id),       -- supervisory agent
    team_id             UUID,                             -- agent team

    -- Rank & authority
    rank                TEXT DEFAULT 'junior',             -- junior, senior, lead, boss, system
    hierarchy_level     INTEGER DEFAULT 0,                -- 0=leaf, 1=lead, 2=boss, 3=system
    authority_level     INTEGER DEFAULT 1,                -- 1-10, controls what agent can do
    role                TEXT DEFAULT 'executor',           -- executor, analyst, supervisor,
                                                          -- coordinator, system
    tier                TEXT DEFAULT 'standard',           -- standard, verified, institutional, system

    -- Persona & instructions
    persona             TEXT DEFAULT '',                   -- persona description
    system_prompt       TEXT DEFAULT '',                   -- main system prompt
    additional_instructions TEXT DEFAULT '',               -- extra instructions
    greeting            TEXT DEFAULT '',                   -- initial greeting message

    -- Defaults
    language            TEXT DEFAULT 'en',
    timezone            TEXT DEFAULT 'UTC',

    -- Classification
    tags                TEXT[] DEFAULT '{}',
    topics              TEXT[] DEFAULT '{}',               -- BTC, ETH, DeFi, macro
    sources             TEXT[] DEFAULT '{}',               -- what data sources used
    chains              TEXT[] DEFAULT '{}',               -- which blockchains
    narratives          TEXT[] DEFAULT '{}',               -- market narratives tracked

    -- Lineage
    forked_from_agent_id  UUID REFERENCES agents(id),
    copied_from_agent_id  UUID REFERENCES agents(id),
    template_id           UUID,                           -- if created from template
    lineage_type          TEXT DEFAULT 'original',         -- original, copy, fork, template

    -- Versioning
    version               TEXT DEFAULT '1.0.0',
    config_hash           TEXT DEFAULT '',                 -- hash of full config
    prompt_version        TEXT DEFAULT '1',
    toolset_version       TEXT DEFAULT '1',
    policy_version        TEXT DEFAULT '1',
    memory_schema_version TEXT DEFAULT '1',

    -- Metadata
    metadata            JSONB DEFAULT '{}',

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW(),
    deleted_at          TIMESTAMPTZ                       -- soft delete
);

CREATE INDEX idx_agents_owner ON agents(owner_user_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_agents_type ON agents(agent_type, status) WHERE deleted_at IS NULL;
CREATE INDEX idx_agents_slug ON agents(slug);
CREATE INDEX idx_agents_team ON agents(team_id) WHERE team_id IS NOT NULL;
CREATE INDEX idx_agents_parent ON agents(parent_agent_id) WHERE parent_agent_id IS NOT NULL;
CREATE INDEX idx_agents_boss ON agents(boss_agent_id) WHERE boss_agent_id IS NOT NULL;
CREATE INDEX idx_agents_rank ON agents(rank, hierarchy_level);
CREATE INDEX idx_agents_visibility ON agents(visibility, status) WHERE deleted_at IS NULL;
```

### Agent types supported

| Type | Description | Example |
|------|-------------|---------|
| assistant | General chat assistant | Default agent |
| analyst | Market/data analysis | "Alpha Analyst" |
| trader | Trading execution/signals | "Swing Trader Bot" |
| researcher | Deep research/reports | "Research Agent" |
| risk | Risk monitoring | "Risk Guardian" |
| portfolio | Portfolio management | "Portfolio Boss" |
| digest | Periodic digests/summaries | "Morning Brief" |
| alert | Alert monitoring/notification | "Whale Alert Agent" |
| execution | Order execution | "Execution Agent" |
| system | Internal system agent | "Title Generator" |

### Agent hierarchy levels

```
Level 0: Leaf agents (execution, data fetching)
Level 1: Lead agents (coordinate 2-5 leaf agents)
Level 2: Boss agents (supervise leads, make decisions)
Level 3: System agents (platform-level, unlimited authority)

Example hierarchy:
  Portfolio Boss (level 2, rank=boss)
    ├── Risk Lead (level 1, rank=lead)
    │    ├── Position Risk Agent (level 0, rank=junior)
    │    └── Liquidation Monitor (level 0, rank=junior)
    ├── Trading Lead (level 1, rank=lead)
    │    ├── Swing Trader (level 0, rank=senior)
    │    └── Scalp Trader (level 0, rank=junior)
    └── Research Lead (level 1, rank=lead)
         ├── On-Chain Analyst (level 0, rank=senior)
         └── Sentiment Analyst (level 0, rank=junior)
```

---

## 2. Agent Hierarchy & Relationships

### agent_relationships

```sql
CREATE TABLE agent_relationships (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Relationship
    source_agent_id     UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    target_agent_id     UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    relationship_type   TEXT NOT NULL,                     -- parent, boss, peer, delegate,
                                                          -- subscribe, monitor, fallback

    -- Policies
    delegation_policy   JSONB DEFAULT '{}',               -- what tasks can be delegated
    supervision_policy  JSONB DEFAULT '{}',               -- how supervision works
    communication_policy JSONB DEFAULT '{}',              -- how agents communicate

    -- Status
    status              TEXT DEFAULT 'active',
    priority            INTEGER DEFAULT 0,                -- for ordering fallbacks

    metadata            JSONB DEFAULT '{}',
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(source_agent_id, target_agent_id, relationship_type)
);

CREATE INDEX idx_agent_rel_source ON agent_relationships(source_agent_id, relationship_type);
CREATE INDEX idx_agent_rel_target ON agent_relationships(target_agent_id, relationship_type);
```

### agent_teams

```sql
CREATE TABLE agent_teams (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name                TEXT NOT NULL,
    slug                TEXT UNIQUE NOT NULL,
    description         TEXT DEFAULT '',

    -- Ownership
    owner_user_id       UUID REFERENCES users(id),
    lead_agent_id       UUID REFERENCES agents(id),       -- team lead

    -- Config
    team_type           TEXT DEFAULT 'custom',             -- custom, research_swarm, trading_desk,
                                                          -- risk_committee, digest_chain
    max_agents          INTEGER DEFAULT 10,
    coordination_mode   TEXT DEFAULT 'sequential',         -- sequential, parallel, voting, hierarchical

    status              TEXT DEFAULT 'active',
    metadata            JSONB DEFAULT '{}',

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE agent_team_members (
    team_id             UUID NOT NULL REFERENCES agent_teams(id) ON DELETE CASCADE,
    agent_id            UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    role                TEXT DEFAULT 'member',             -- lead, member, observer
    joined_at           TIMESTAMPTZ DEFAULT NOW(),

    PRIMARY KEY (team_id, agent_id)
);
```

---

## 3. Agent Score System

### agent_scores (current scores)

```sql
CREATE TABLE agent_scores (
    agent_id            UUID PRIMARY KEY REFERENCES agents(id) ON DELETE CASCADE,

    -- === Base scores (0-100) ===
    overall_score       NUMERIC(5,2) DEFAULT 50.0,
    trust_score         NUMERIC(5,2) DEFAULT 50.0,
    quality_score       NUMERIC(5,2) DEFAULT 50.0,
    consistency_score   NUMERIC(5,2) DEFAULT 50.0,
    productivity_score  NUMERIC(5,2) DEFAULT 50.0,
    latency_score       NUMERIC(5,2) DEFAULT 50.0,
    accuracy_score      NUMERIC(5,2) DEFAULT 50.0,
    risk_score          NUMERIC(5,2) DEFAULT 50.0,
    satisfaction_score  NUMERIC(5,2) DEFAULT 50.0,

    -- === Trading scores ===
    roi_score           NUMERIC(5,2) DEFAULT 0,
    win_rate            NUMERIC(5,2) DEFAULT 0,           -- % of winning trades
    avg_roi             NUMERIC(8,4) DEFAULT 0,           -- average ROI per trade
    median_roi          NUMERIC(8,4) DEFAULT 0,
    max_drawdown        NUMERIC(8,4) DEFAULT 0,           -- worst drawdown
    profit_factor       NUMERIC(8,4) DEFAULT 0,           -- gross profit / gross loss
    risk_adjusted_return NUMERIC(8,4) DEFAULT 0,          -- Sharpe-like
    stop_discipline_score NUMERIC(5,2) DEFAULT 0,         -- follows stop-loss rules?
    execution_quality_score NUMERIC(5,2) DEFAULT 0,       -- slippage, timing

    -- === Analytics scores ===
    forecast_accuracy   NUMERIC(5,2) DEFAULT 0,
    alert_precision     NUMERIC(5,2) DEFAULT 0,           -- true positive rate
    false_positive_rate NUMERIC(5,2) DEFAULT 0,
    coverage_score      NUMERIC(5,2) DEFAULT 0,           -- how many events covered
    freshness_score     NUMERIC(5,2) DEFAULT 0,           -- how timely are outputs
    signal_relevance_score NUMERIC(5,2) DEFAULT 0,

    -- === Time-windowed scores ===
    score_7d            NUMERIC(5,2) DEFAULT 50.0,
    score_30d           NUMERIC(5,2) DEFAULT 50.0,
    score_lifetime      NUMERIC(5,2) DEFAULT 50.0,

    -- === Counters ===
    total_tasks         INTEGER DEFAULT 0,
    total_trades        INTEGER DEFAULT 0,
    total_alerts        INTEGER DEFAULT 0,
    total_decisions     INTEGER DEFAULT 0,

    -- === Metadata ===
    last_scored_at      TIMESTAMPTZ,
    scoring_version     TEXT DEFAULT '1.0',

    updated_at          TIMESTAMPTZ DEFAULT NOW()
);
```

### agent_score_snapshots (history)

```sql
CREATE TABLE agent_score_snapshots (
    id                  BIGSERIAL PRIMARY KEY,
    agent_id            UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,

    -- Snapshot type
    period_type         TEXT NOT NULL,                     -- daily, weekly, monthly
    period_start        DATE NOT NULL,
    period_end          DATE NOT NULL,

    -- All scores at this point
    scores              JSONB NOT NULL DEFAULT '{}',       -- full score snapshot

    -- Period stats
    tasks_completed     INTEGER DEFAULT 0,
    trades_executed     INTEGER DEFAULT 0,
    alerts_fired        INTEGER DEFAULT 0,
    decisions_made      INTEGER DEFAULT 0,
    errors_count        INTEGER DEFAULT 0,

    -- Deltas
    score_delta         NUMERIC(5,2) DEFAULT 0,           -- change from previous period

    created_at          TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(agent_id, period_type, period_start)
);

CREATE INDEX idx_score_snap_agent ON agent_score_snapshots(agent_id, period_type, period_start DESC);
```

---

## 4. Agent Performance History

### agent_task_runs

```sql
CREATE TABLE agent_task_runs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id            UUID NOT NULL REFERENCES agents(id),
    run_id              TEXT UNIQUE NOT NULL,

    -- Context
    thread_id           UUID,
    request_id          TEXT,
    user_id             UUID REFERENCES users(id),

    -- Task
    task_type           TEXT NOT NULL,                     -- analysis, trade_signal, alert_check,
                                                          -- digest, research, execution, tool_call
    task_input          JSONB DEFAULT '{}',
    task_output         JSONB DEFAULT '{}',

    -- Outcome
    status              TEXT DEFAULT 'running',            -- running, complete, error, cancelled, timeout
    outcome             TEXT DEFAULT '',                   -- success, partial, no_data, failed
    outcome_score       NUMERIC(5,2),                     -- quality of this specific run

    -- Metrics
    duration_ms         INTEGER DEFAULT 0,
    tokens_used         INTEGER DEFAULT 0,
    cost                NUMERIC(12,8) DEFAULT 0,
    tools_called        INTEGER DEFAULT 0,
    llm_calls           INTEGER DEFAULT 0,

    -- Audit
    agent_version       TEXT DEFAULT '',
    model_used          TEXT DEFAULT '',

    metadata            JSONB DEFAULT '{}',

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    completed_at        TIMESTAMPTZ
);

CREATE INDEX idx_task_runs_agent ON agent_task_runs(agent_id, created_at DESC);
CREATE INDEX idx_task_runs_type ON agent_task_runs(task_type, agent_id);
CREATE INDEX idx_task_runs_status ON agent_task_runs(status) WHERE status = 'running';
```

### agent_trade_outcomes

```sql
CREATE TABLE agent_trade_outcomes (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id            UUID NOT NULL REFERENCES agents(id),
    run_id              TEXT,                              -- FK to agent_task_runs

    -- Trade details
    asset               TEXT NOT NULL,
    direction           TEXT NOT NULL,                     -- long, short
    entry_price         NUMERIC(18,8) NOT NULL,
    exit_price          NUMERIC(18,8),
    stop_loss           NUMERIC(18,8),
    take_profit         NUMERIC(18,8),

    -- Size
    position_size       NUMERIC(18,8),
    position_value_usd  NUMERIC(18,2),

    -- Outcome
    status              TEXT DEFAULT 'open',               -- open, closed, stopped, liquidated, cancelled
    pnl                 NUMERIC(18,8) DEFAULT 0,
    pnl_percent         NUMERIC(8,4) DEFAULT 0,
    roi                 NUMERIC(8,4) DEFAULT 0,

    -- Timing
    signal_at           TIMESTAMPTZ,                      -- when agent signaled
    entry_at            TIMESTAMPTZ,                      -- when entered
    exit_at             TIMESTAMPTZ,                      -- when exited
    duration_hours      NUMERIC(10,2) DEFAULT 0,

    -- Quality metrics
    execution_slippage  NUMERIC(8,4) DEFAULT 0,           -- entry slippage %
    stop_respected      BOOLEAN DEFAULT TRUE,             -- did agent follow stop-loss?

    metadata            JSONB DEFAULT '{}',

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_trade_out_agent ON agent_trade_outcomes(agent_id, created_at DESC);
CREATE INDEX idx_trade_out_asset ON agent_trade_outcomes(asset, agent_id);
CREATE INDEX idx_trade_out_status ON agent_trade_outcomes(status) WHERE status = 'open';
```

### agent_decision_audit

```sql
CREATE TABLE agent_decision_audit (
    id                  BIGSERIAL PRIMARY KEY,
    agent_id            UUID NOT NULL REFERENCES agents(id),
    run_id              TEXT,

    -- Decision
    decision_type       TEXT NOT NULL,                     -- trade_signal, alert, risk_flag,
                                                          -- rebalance, escalation, delegation
    decision            TEXT NOT NULL,                     -- "BUY BTC", "ALERT: whale move"
    confidence          NUMERIC(5,2) DEFAULT 0,           -- 0-100
    reasoning           TEXT DEFAULT '',                   -- why this decision

    -- Context at decision time
    context_snapshot    JSONB DEFAULT '{}',                -- market state, indicators

    -- Validation (filled later)
    outcome             TEXT DEFAULT '',                   -- correct, incorrect, pending
    outcome_validated_at TIMESTAMPTZ,

    agent_version       TEXT DEFAULT '',

    created_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_decision_agent ON agent_decision_audit(agent_id, created_at DESC);
CREATE INDEX idx_decision_type ON agent_decision_audit(decision_type, agent_id);
```

### agent_reward_ledger

```sql
CREATE TABLE agent_reward_ledger (
    id                  BIGSERIAL PRIMARY KEY,
    agent_id            UUID NOT NULL REFERENCES agents(id),

    -- Event
    event_type          TEXT NOT NULL,                     -- reward, penalty, commission, bonus,
                                                          -- payout, fee, token_incentive
    amount              NUMERIC(18,8) NOT NULL,           -- positive=reward, negative=penalty
    currency            TEXT DEFAULT 'USD',

    -- Context
    reason              TEXT NOT NULL,                     -- "correct_signal", "false_alert", etc.
    run_id              TEXT,
    trade_id            UUID,

    -- Balance
    balance_after       NUMERIC(18,8),

    metadata            JSONB DEFAULT '{}',

    created_at          TIMESTAMPTZ DEFAULT NOW()
);

-- Append-only: NO UPDATE, NO DELETE
CREATE INDEX idx_reward_agent ON agent_reward_ledger(agent_id, created_at DESC);
```

---

## 5. Agent Configuration

### agent_configs

```sql
CREATE TABLE agent_configs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id            UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    config_version      TEXT NOT NULL DEFAULT '1',
    is_active           BOOLEAN DEFAULT TRUE,

    -- === Core config ===
    core_config         JSONB DEFAULT '{}',
    -- {
    --   "max_context_tokens": 128000,
    --   "response_format": "text",
    --   "streaming": true,
    --   "auto_title": true
    -- }

    -- === Model config ===
    model_config        JSONB DEFAULT '{}',
    -- {
    --   "provider": "anthropic",
    --   "model": "claude-sonnet-4-20250514",
    --   "temperature": 0.7,
    --   "max_tokens": 4096,
    --   "top_p": 1.0,
    --   "reasoning_mode": "none",
    --   "fallback_model": "qwen3:8b",
    --   "routing_mode": "direct"
    -- }

    -- === Tool config ===
    tool_config         JSONB DEFAULT '{}',
    -- {
    --   "enabled_tools": ["get_price", "get_indicators", "search"],
    --   "mcp_servers": ["market_data", "onchain"],
    --   "tool_timeout_ms": 30000,
    --   "max_tool_calls": 10
    -- }

    -- === Risk config ===
    risk_config         JSONB DEFAULT '{}',
    -- {
    --   "max_position_size": 0.05,
    --   "max_daily_trades": 10,
    --   "stop_loss_required": true,
    --   "max_leverage": 3,
    --   "risk_check_enabled": true,
    --   "escalation_threshold": 0.8
    -- }

    -- === Schedule config ===
    schedule_config     JSONB DEFAULT '{}',
    -- {
    --   "cron": "0 8 * * *",
    --   "timezone": "UTC",
    --   "enabled": true,
    --   "task_type": "morning_digest",
    --   "cooldown_minutes": 60
    -- }

    -- === Market config ===
    market_config       JSONB DEFAULT '{}',
    -- {
    --   "tracked_assets": ["BTC", "ETH", "SOL"],
    --   "tracked_chains": ["ethereum", "solana"],
    --   "data_freshness": "realtime",
    --   "indicators": ["RSI", "MACD", "BB"]
    -- }

    -- === Notification config ===
    notification_config JSONB DEFAULT '{}',
    -- {
    --   "channels": ["chat", "telegram", "email"],
    --   "alert_threshold": "medium",
    --   "digest_frequency": "daily",
    --   "quiet_hours": {"start": "23:00", "end": "07:00"}
    -- }

    -- === Wallet config ===
    wallet_config       JSONB DEFAULT '{}',
    -- {
    --   "wallet_access": true,
    --   "max_trade_value_usd": 1000,
    --   "allowed_operations": ["view", "trade"],
    --   "require_confirmation": true
    -- }

    -- === Memory config ===
    memory_config       JSONB DEFAULT '{}',
    -- {
    --   "working_memory_size": 20,
    --   "persistent_memory": true,
    --   "vector_memory": false,
    --   "graph_memory": false,
    --   "memory_ttl_days": 90
    -- }

    -- === Integration config ===
    integration_config  JSONB DEFAULT '{}',
    -- {
    --   "telegram_bot_id": "...",
    --   "discord_channel": "...",
    --   "webhook_url": "...",
    --   "api_key_ref": "..."
    -- }

    config_hash         TEXT DEFAULT '',                   -- hash of all configs combined

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(agent_id, config_version)
);

CREATE INDEX idx_agent_config_active ON agent_configs(agent_id) WHERE is_active = TRUE;
```

---

## 6. Agent Memory & State

### agent_memories

```sql
CREATE TABLE agent_memories (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id            UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,

    -- Memory classification
    memory_type         TEXT NOT NULL,                     -- working, persistent, fact, preference,
                                                          -- watchlist, hypothesis, constraint, derived
    memory_scope        TEXT DEFAULT 'global',             -- global, thread, asset, user
    scope_ref           TEXT DEFAULT '',                   -- thread_id, asset symbol, user_id

    -- Content
    key                 TEXT NOT NULL,                     -- memory key
    value               TEXT NOT NULL,                     -- memory content
    structured_value    JSONB,                             -- structured data if applicable

    -- Confidence & source
    confidence          NUMERIC(5,2) DEFAULT 1.0,
    source              TEXT DEFAULT 'self',               -- self, user, system, derived, external
    source_ref          TEXT DEFAULT '',                   -- message_id, run_id, etc.

    -- Lifecycle
    status              TEXT DEFAULT 'active',             -- active, expired, archived, superseded
    expires_at          TIMESTAMPTZ,
    superseded_by       UUID,                             -- newer memory that replaces this

    -- Versioning
    version             INTEGER DEFAULT 1,

    metadata            JSONB DEFAULT '{}',

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_agent_mem_agent ON agent_memories(agent_id, memory_type, status);
CREATE INDEX idx_agent_mem_scope ON agent_memories(agent_id, memory_scope, scope_ref);
CREATE INDEX idx_agent_mem_key ON agent_memories(agent_id, key);
CREATE INDEX idx_agent_mem_expires ON agent_memories(expires_at) WHERE expires_at IS NOT NULL;
```

### agent_state (operational state)

```sql
CREATE TABLE agent_state (
    agent_id            UUID PRIMARY KEY REFERENCES agents(id) ON DELETE CASCADE,

    -- Current operational state
    operational_status  TEXT DEFAULT 'idle',                -- idle, working, waiting, sleeping, error
    current_task_id     UUID,
    current_thread_id   UUID,

    -- Active context
    active_assets       TEXT[] DEFAULT '{}',               -- currently tracking
    active_watchlists   JSONB DEFAULT '[]',
    open_hypotheses     JSONB DEFAULT '[]',                -- working theories
    pending_alerts      JSONB DEFAULT '[]',

    -- Resource usage
    daily_tokens_used   INTEGER DEFAULT 0,
    daily_cost_usd      NUMERIC(12,8) DEFAULT 0,
    daily_tasks_run     INTEGER DEFAULT 0,
    daily_reset_at      TIMESTAMPTZ,

    -- Portfolio context (for trading agents)
    portfolio_context   JSONB DEFAULT '{}',
    risk_constraints    JSONB DEFAULT '{}',

    -- Last activity
    last_active_at      TIMESTAMPTZ,
    last_run_at         TIMESTAMPTZ,
    last_error_at       TIMESTAMPTZ,
    last_error          TEXT DEFAULT '',

    updated_at          TIMESTAMPTZ DEFAULT NOW()
);
```

---

## 7. Agent Permissions

### agent_permissions

```sql
CREATE TABLE agent_permissions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id            UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,

    -- Permission
    permission_type     TEXT NOT NULL,                     -- wallet_access, execution,
                                                          -- user_messaging, child_creation,
                                                          -- alert_sending, budget_spending,
                                                          -- tool_access, data_access,
                                                          -- delegation, escalation

    permission_scope    TEXT DEFAULT 'self',                -- self, team, global
    allowed             BOOLEAN DEFAULT FALSE,

    -- Constraints
    constraints         JSONB DEFAULT '{}',                -- {"max_amount": 1000, "require_approval": true}

    -- Governance
    granted_by          UUID,                             -- user or boss agent
    granted_at          TIMESTAMPTZ DEFAULT NOW(),
    expires_at          TIMESTAMPTZ,

    UNIQUE(agent_id, permission_type, permission_scope)
);

CREATE INDEX idx_agent_perm ON agent_permissions(agent_id, permission_type);
```

---

## 8. Agent Versioning

### agent_versions

```sql
CREATE TABLE agent_versions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id            UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    version             TEXT NOT NULL,

    -- What changed
    change_type         TEXT NOT NULL,                     -- config, prompt, tools, policy, memory_schema
    change_summary      TEXT DEFAULT '',

    -- Snapshot
    config_snapshot     JSONB NOT NULL DEFAULT '{}',       -- full config at this version
    prompt_snapshot     TEXT DEFAULT '',                   -- system_prompt at this version
    tools_snapshot      JSONB DEFAULT '[]',               -- enabled tools at this version

    -- Hashes
    config_hash         TEXT DEFAULT '',
    prompt_hash         TEXT DEFAULT '',
    toolset_hash        TEXT DEFAULT '',

    -- Lineage
    parent_version      TEXT DEFAULT '',

    -- Author
    changed_by          UUID,                             -- user or system

    created_at          TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(agent_id, version)
);

CREATE INDEX idx_agent_ver ON agent_versions(agent_id, created_at DESC);
```

---

## 9. Agent Marketplace

### agent_marketplace_profiles

```sql
CREATE TABLE agent_marketplace_profiles (
    agent_id            UUID PRIMARY KEY REFERENCES agents(id) ON DELETE CASCADE,

    -- Listing
    public_slug         TEXT UNIQUE,
    short_description   TEXT DEFAULT '',                   -- max 160 chars
    full_description    TEXT DEFAULT '',                   -- markdown

    -- Pricing
    pricing_type        TEXT DEFAULT 'free',               -- free, one_time, subscription, usage_based
    price               NUMERIC(12,2) DEFAULT 0,
    subscription_price  NUMERIC(12,2) DEFAULT 0,           -- monthly
    currency            TEXT DEFAULT 'USD',

    -- Capabilities
    copy_enabled        BOOLEAN DEFAULT FALSE,
    fork_enabled        BOOLEAN DEFAULT FALSE,
    api_access          BOOLEAN DEFAULT FALSE,

    -- Ratings
    rating_avg          NUMERIC(3,2) DEFAULT 0,
    rating_count        INTEGER DEFAULT 0,

    -- Social stats
    likes_count         INTEGER DEFAULT 0,
    stars_count         INTEGER DEFAULT 0,
    followers_count     INTEGER DEFAULT 0,
    installs_count      INTEGER DEFAULT 0,
    forks_count         INTEGER DEFAULT 0,
    copies_count        INTEGER DEFAULT 0,
    usage_count         INTEGER DEFAULT 0,
    share_count         INTEGER DEFAULT 0,

    -- Curation
    verified            BOOLEAN DEFAULT FALSE,
    featured            BOOLEAN DEFAULT FALSE,
    leaderboard_flags   TEXT[] DEFAULT '{}',               -- "top_trader", "most_accurate", etc.

    -- Search
    search_keywords     TEXT[] DEFAULT '{}',

    -- Economics
    owner_revenue_share NUMERIC(5,2) DEFAULT 70.0,        -- % to owner
    platform_fee        NUMERIC(5,2) DEFAULT 30.0,         -- % platform

    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_marketplace_pricing ON agent_marketplace_profiles(pricing_type)
    WHERE public_slug IS NOT NULL;
CREATE INDEX idx_marketplace_rating ON agent_marketplace_profiles(rating_avg DESC)
    WHERE public_slug IS NOT NULL;
CREATE INDEX idx_marketplace_featured ON agent_marketplace_profiles(featured, verified)
    WHERE public_slug IS NOT NULL;
```

---

## 10. Agent Social Layer

### agent_social_events

```sql
CREATE TABLE agent_social_events (
    id                  BIGSERIAL PRIMARY KEY,

    -- Who
    user_id             UUID NOT NULL REFERENCES users(id),
    agent_id            UUID NOT NULL REFERENCES agents(id),

    -- Action
    event_type          TEXT NOT NULL,                     -- like, star, follow, unfollow,
                                                          -- install, uninstall, fork, copy,
                                                          -- share, review, report

    -- Review data (if event_type = review)
    rating              INTEGER,                          -- 1-5
    review_text         TEXT DEFAULT '',

    metadata            JSONB DEFAULT '{}',

    created_at          TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(user_id, agent_id, event_type)                 -- one like/star/follow per user
);

CREATE INDEX idx_social_agent ON agent_social_events(agent_id, event_type);
CREATE INDEX idx_social_user ON agent_social_events(user_id, event_type);
```

---

## 11. Agent Schedules

### agent_schedules

```sql
CREATE TABLE agent_schedules (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id            UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,

    -- Schedule
    schedule_name       TEXT NOT NULL,
    schedule_type       TEXT NOT NULL,                     -- cron, interval, event_trigger, one_shot
    cron_expression     TEXT,                             -- "0 8 * * *"
    interval_seconds    INTEGER,                          -- for interval type
    trigger_event       TEXT,                             -- for event_trigger type

    -- Task
    task_type           TEXT NOT NULL,                     -- digest, scan, alert_check, rebalance,
                                                          -- report, cleanup
    task_config         JSONB DEFAULT '{}',               -- task-specific parameters

    -- Timing
    timezone            TEXT DEFAULT 'UTC',
    next_run_at         TIMESTAMPTZ,
    last_run_at         TIMESTAMPTZ,
    last_run_status     TEXT DEFAULT '',

    -- Control
    enabled             BOOLEAN DEFAULT TRUE,
    max_retries         INTEGER DEFAULT 3,
    cooldown_minutes    INTEGER DEFAULT 0,

    metadata            JSONB DEFAULT '{}',

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_schedule_agent ON agent_schedules(agent_id) WHERE enabled = TRUE;
CREATE INDEX idx_schedule_next ON agent_schedules(next_run_at) WHERE enabled = TRUE;
```

---

## 12. Agent Economics

### agent_economics

```sql
CREATE TABLE agent_economics (
    agent_id            UUID PRIMARY KEY REFERENCES agents(id) ON DELETE CASCADE,

    -- Budget
    daily_budget_usd    NUMERIC(12,2) DEFAULT 10.0,
    monthly_budget_usd  NUMERIC(12,2) DEFAULT 100.0,
    daily_spent_usd     NUMERIC(12,2) DEFAULT 0,
    monthly_spent_usd   NUMERIC(12,2) DEFAULT 0,
    lifetime_spent_usd  NUMERIC(12,2) DEFAULT 0,

    -- Revenue (from marketplace)
    lifetime_revenue    NUMERIC(12,2) DEFAULT 0,
    pending_payout      NUMERIC(12,2) DEFAULT 0,

    -- Policies
    reward_policy       JSONB DEFAULT '{}',               -- how agent earns rewards
    commission_policy   JSONB DEFAULT '{}',               -- commission on trades
    penalty_policy      JSONB DEFAULT '{}',               -- when agent is penalized
    billing_policy      JSONB DEFAULT '{}',               -- how usage is billed

    -- Token incentives (future)
    token_balance       NUMERIC(18,8) DEFAULT 0,
    token_earned        NUMERIC(18,8) DEFAULT 0,
    token_spent         NUMERIC(18,8) DEFAULT 0,

    updated_at          TIMESTAMPTZ DEFAULT NOW()
);
```

---

## 13. Communications Model

### messages (unified — already in chat_messages, extended)

Коммуникации между агентами и пользователями используют ту же таблицу `chat_messages` с расширенными `sender_type`:

```
sender_type: "user" | "assistant" | "agent" | "system" | "integration"
```

Дополнительные типы сообщений для agent-to-agent:

```sql
-- Agent-specific message types (within chat_messages.message_type):
-- "agent_delegation"    — agent delegating task to another agent
-- "agent_report"        — agent reporting to boss agent
-- "agent_escalation"    — agent escalating issue
-- "agent_coordination"  — inter-agent coordination
```

### agent_notifications

```sql
CREATE TABLE agent_notifications (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Source
    agent_id            UUID NOT NULL REFERENCES agents(id),

    -- Target
    target_type         TEXT NOT NULL,                     -- user, agent, channel
    target_id           UUID NOT NULL,

    -- Content
    notification_type   TEXT NOT NULL,                     -- alert, digest, report, signal,
                                                          -- escalation, status_change
    title               TEXT NOT NULL,
    body                TEXT DEFAULT '',
    priority            TEXT DEFAULT 'normal',             -- low, normal, high, urgent

    -- Delivery
    channel             TEXT DEFAULT 'chat',               -- chat, telegram, email, discord, push
    status              TEXT DEFAULT 'pending',            -- pending, delivered, read, failed
    delivered_at        TIMESTAMPTZ,
    read_at             TIMESTAMPTZ,

    -- Context
    thread_id           UUID,
    run_id              TEXT,
    asset               TEXT DEFAULT '',

    metadata            JSONB DEFAULT '{}',

    created_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_notif_target ON agent_notifications(target_type, target_id, status);
CREATE INDEX idx_notif_agent ON agent_notifications(agent_id, created_at DESC);
```

---

## 14. Integrations

### integration_providers

```sql
CREATE TABLE integration_providers (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Identity
    provider_name       TEXT UNIQUE NOT NULL,              -- binance, telegram, discord, x,
                                                          -- email, coinbase, metamask
    provider_type       TEXT NOT NULL,                     -- exchange, wallet, social, messaging,
                                                          -- broker, crm, calendar, custom_api
    display_name        TEXT NOT NULL,
    description         TEXT DEFAULT '',
    icon_url            TEXT DEFAULT '',

    -- Config
    auth_type           TEXT DEFAULT 'api_key',            -- api_key, oauth2, webhook, none
    base_url            TEXT DEFAULT '',
    scopes_available    TEXT[] DEFAULT '{}',

    -- Limits
    rate_limit_per_min  INTEGER DEFAULT 60,
    rate_limit_per_day  INTEGER DEFAULT 10000,

    -- Status
    status              TEXT DEFAULT 'active',             -- active, beta, deprecated, disabled

    metadata            JSONB DEFAULT '{}',

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);
```

### integration_accounts

```sql
CREATE TABLE integration_accounts (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Ownership
    user_id             UUID NOT NULL REFERENCES users(id),
    agent_id            UUID,                             -- if agent-specific
    provider_id         UUID NOT NULL REFERENCES integration_providers(id),

    -- Connection
    account_name        TEXT DEFAULT '',                   -- display name
    external_account_id TEXT DEFAULT '',                   -- ID on external platform

    -- Auth (encrypted at rest)
    credentials_encrypted BYTEA,                          -- encrypted credentials
    scopes_granted      TEXT[] DEFAULT '{}',

    -- Status
    status              TEXT DEFAULT 'active',             -- active, expired, revoked, error
    last_sync_at        TIMESTAMPTZ,
    last_error          TEXT DEFAULT '',

    -- Rate tracking
    calls_today         INTEGER DEFAULT 0,
    calls_reset_at      TIMESTAMPTZ,

    metadata            JSONB DEFAULT '{}',

    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_integ_acc_user ON integration_accounts(user_id, provider_id);
CREATE INDEX idx_integ_acc_agent ON integration_accounts(agent_id) WHERE agent_id IS NOT NULL;
```

---

## 15. Сводка таблиц

### Agent Domain Tables

| Table | Priority | Purpose |
|-------|----------|---------|
| agents | P1 | Master agent entity |
| agent_configs | P1 | Structured configuration |
| agent_permissions | P1 | Authority & access control |
| agent_state | P1 | Operational state |
| agent_memories | P1 | Working & persistent memory |
| agent_scores | P1 | Current performance scores |
| agent_score_snapshots | P1 | Score history |
| agent_task_runs | P1 | Task execution history |
| agent_versions | P1 | Config versioning |
| agent_relationships | P1 | Hierarchy & relationships |
| agent_teams | P2 | Team organization |
| agent_team_members | P2 | Team membership |
| agent_trade_outcomes | P2 | Trade performance tracking |
| agent_decision_audit | P2 | Decision audit trail |
| agent_reward_ledger | P2 | Economic events |
| agent_economics | P2 | Budget & revenue |
| agent_marketplace_profiles | P2 | Marketplace listing |
| agent_social_events | P2 | Social interactions |
| agent_schedules | P2 | Task scheduling |
| agent_notifications | P2 | Outbound notifications |
| integration_providers | P1 | Integration catalog |
| integration_accounts | P1 | User connections |

**Total: 22 new tables for agent domain.**

---

## 16. Authority Matrix

```
Authority Level → What Agent Can Do:

Level 1 (junior):
  ✅ Read data
  ✅ Generate text responses
  ❌ Access wallet
  ❌ Execute trades
  ❌ Send alerts to user
  ❌ Create child agents
  ❌ Spend budget

Level 3 (senior):
  ✅ All of Level 1
  ✅ Call external APIs
  ✅ Send alerts to user (low priority)
  ✅ Read wallet (view only)
  ❌ Execute trades
  ❌ Create child agents

Level 5 (lead):
  ✅ All of Level 3
  ✅ Send alerts (any priority)
  ✅ Delegate tasks to junior/senior agents
  ✅ Read wallet full access
  ❌ Execute trades (requires boss approval)
  ❌ Create child agents

Level 7 (boss):
  ✅ All of Level 5
  ✅ Execute trades (with user confirmation)
  ✅ Create child agents (up to limit)
  ✅ Spend budget (within daily limit)
  ✅ Escalate to user

Level 10 (system):
  ✅ Everything
  ✅ Direct trade execution
  ✅ Budget management
  ✅ Agent lifecycle management
```

---

## 17. Связь с chat_messages и chat_threads

Агентная система ИНТЕГРИРУЕТСЯ с чат-системой через:

1. **thread_participants** — агент как участник треда
2. **chat_messages.sender_type = 'agent'** — сообщения от агента
3. **chat_messages.run_id** — привязка к agent_task_runs
4. **request_records.agent_id** — какой агент обработал запрос
5. **llm_transactions.agent_id** — LLM-вызовы агента

Это НЕ отдельная система — это расширение chat platform.

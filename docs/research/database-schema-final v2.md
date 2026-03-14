-- ============================================================================
-- RADIANT PLATFORM — CORE SCHEMA v1.0
-- Target: PostgreSQL 16+
-- Scope: P1 transactional core (control-plane + runtime-state)
-- Rule: No raw market history, no full OHLCV, no social corpora here.
--        Only control-plane, runtime-state, metadata, refs, billing, audit.
-- Migration note: canonical identity is UUID `users.id`; legacy TEXT IDs are
-- mapped into `users.external_id` during backfill/cutover.
-- Alembic packaging: see `docs/research/database-schema-v2-alembic-packaging.md`.
-- ============================================================================

-- ============================================================================
-- 0. EXTENSIONS & ENUMS
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";      -- gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS "pg_trgm";       -- trigram indexes for search

-- ---------- workspace / org ----------

CREATE TYPE workspace_role AS ENUM (
    'owner', 'admin', 'member', 'viewer', 'billing'
);

CREATE TYPE workspace_plan AS ENUM (
    'free', 'starter', 'pro', 'business', 'enterprise'
);

-- ---------- user linked accounts ----------

CREATE TYPE linked_account_provider AS ENUM (
    'telegram', 'x', 'discord', 'google', 'apple', 'github', 'custom'
);

CREATE TYPE linked_account_status AS ENUM (
    'active', 'revoked', 'expired', 'error'
);

-- ---------- conversation ----------

CREATE TYPE conversation_type AS ENUM (
    'agent_chat',       -- user ↔ agent(s)
    'human_chat',       -- user ↔ user
    'mixed',            -- user ↔ user + agent
    'system'            -- system-generated (alerts, digests)
);

CREATE TYPE conversation_status AS ENUM (
    'active', 'archived', 'deleted'
);

-- ---------- message ----------

CREATE TYPE message_role AS ENUM (
    'user', 'assistant', 'system', 'tool', 'agent', 'human_participant'
);

CREATE TYPE message_part_type AS ENUM (
    'text', 'tool_call', 'tool_result', 'widget_ref',
    'attachment_ref', 'image_ref', 'code', 'error',
    'thinking', 'citation', 'structured_data'
);

-- ---------- request / processing ----------

CREATE TYPE request_status AS ENUM (
    'pending', 'running', 'streaming', 'awaiting_tool',
    'awaiting_approval', 'completed', 'failed', 'cancelled', 'timeout'
);

CREATE TYPE request_step_type AS ENUM (
    'llm_call', 'tool_call', 'tool_result', 'agent_delegation',
    'human_approval', 'serving_fetch', 'cache_hit', 'policy_check',
    'wallet_action', 'aggregation', 'scoring'
);

CREATE TYPE request_step_status AS ENUM (
    'pending', 'running', 'completed', 'failed', 'skipped', 'timeout'
);

-- ---------- widget ----------

CREATE TYPE widget_type AS ENUM (
    'token_card', 'chart', 'whale_table', 'indicator_pack',
    'portfolio_summary', 'alert_card', 'execution_card',
    'news_digest', 'social_digest', 'risk_card', 'comparison_table',
    'prediction_card', 'agent_card', 'custom'
);

-- ---------- agent ----------

CREATE TYPE agent_status AS ENUM (
    'draft', 'active', 'paused', 'archived', 'banned'
);

CREATE TYPE agent_visibility AS ENUM (
    'private', 'workspace', 'public', 'marketplace'
);

CREATE TYPE agent_role AS ENUM (
    'research', 'digest', 'monitoring', 'execution',
    'portfolio', 'risk', 'alert', 'boss', 'supervisor', 'custom'
);

CREATE TYPE agent_run_status AS ENUM (
    'queued', 'running', 'awaiting_tool', 'awaiting_approval',
    'completed', 'failed', 'cancelled', 'timeout'
);

CREATE TYPE agent_run_trigger AS ENUM (
    'user_message', 'schedule', 'event', 'delegation',
    'alert', 'webhook', 'system', 'manual'
);

-- ---------- alert ----------

CREATE TYPE alert_severity AS ENUM (
    'info', 'warning', 'critical'
);

CREATE TYPE alert_status AS ENUM (
    'active', 'triggered', 'paused', 'expired', 'deleted'
);

-- ---------- wallet / execution ----------

CREATE TYPE wallet_type AS ENUM (
    'evm', 'solana', 'bitcoin', 'custodial', 'mpc'
);

CREATE TYPE execution_intent_status AS ENUM (
    'draft', 'pending_approval', 'approved', 'simulating',
    'executing', 'completed', 'failed', 'rejected', 'expired'
);

CREATE TYPE execution_action_type AS ENUM (
    'swap', 'bridge', 'limit_order', 'stop_loss', 'take_profit',
    'transfer', 'stake', 'unstake', 'approve_token',
    'position_open', 'position_close', 'position_adjust'
);

-- ---------- billing ----------

CREATE TYPE billing_event_type AS ENUM (
    'llm_usage', 'tool_usage', 'agent_run', 'storage',
    'execution_fee', 'marketplace_fee', 'subscription',
    'credit_topup', 'refund', 'reward_payout'
);

CREATE TYPE ledger_direction AS ENUM ('debit', 'credit');

-- ---------- notification ----------

CREATE TYPE notification_channel AS ENUM (
    'in_app', 'email', 'telegram', 'push', 'webhook'
);

CREATE TYPE notification_status AS ENUM (
    'pending', 'sent', 'delivered', 'failed', 'read'
);

-- ---------- integration ----------

CREATE TYPE integration_type AS ENUM (
    'telegram', 'discord', 'slack', 'email', 'webhook',
    'exchange_cex', 'wallet_provider', 'data_provider', 'custom'
);

CREATE TYPE integration_status AS ENUM (
    'active', 'paused', 'revoked', 'error'
);

-- ---------- audit ----------

CREATE TYPE audit_category AS ENUM (
    'auth', 'conversation', 'agent', 'wallet', 'execution',
    'billing', 'admin', 'marketplace', 'integration', 'system'
);


-- ============================================================================
-- 1. IDENTITY & WORKSPACE DOMAIN
-- ============================================================================

CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_id     TEXT UNIQUE,                    -- SSO / auth provider id
    username        TEXT UNIQUE NOT NULL,           -- app-visible nickname / handle
    email           TEXT UNIQUE,                    -- optional, may be absent in auth claims
    display_name    TEXT NOT NULL,
    avatar_url      TEXT,
    locale          TEXT DEFAULT 'en',
    timezone        TEXT DEFAULT 'UTC',
    status          TEXT NOT NULL DEFAULT 'active',  -- active / suspended / deleted
    onboarding      JSONB DEFAULT '{}',
    preferences     JSONB DEFAULT '{}',
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE workspaces (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    slug            TEXT UNIQUE NOT NULL,
    owner_id        UUID NOT NULL REFERENCES users(id),
    plan            workspace_plan NOT NULL DEFAULT 'free',
    settings        JSONB DEFAULT '{}',
    quotas          JSONB DEFAULT '{}',     -- max_agents, max_runs_day, max_tokens_month, etc.
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE workspace_members (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role            workspace_role NOT NULL DEFAULT 'member',
    permissions     JSONB DEFAULT '{}',
    joined_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (workspace_id, user_id)
);

CREATE INDEX idx_workspace_members_user ON workspace_members(user_id);
CREATE INDEX idx_workspace_members_ws   ON workspace_members(workspace_id);

CREATE TABLE user_linked_accounts (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider            linked_account_provider NOT NULL,
    -- Provider-specific subject id (chat_id for telegram, user id for X)
    provider_account_id TEXT NOT NULL,
    username            TEXT,
    display_name        TEXT,
    profile_url         TEXT,
    avatar_url          TEXT,
    status              linked_account_status NOT NULL DEFAULT 'active',
    -- Scopes/tokens are references only (secrets in vault)
    scopes              JSONB DEFAULT '[]',
    credentials_ref     TEXT,
    linked_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_used_at        TIMESTAMPTZ,
    metadata            JSONB DEFAULT '{}',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (provider, provider_account_id),
    UNIQUE (user_id, provider)
);

CREATE INDEX idx_user_linked_accounts_user     ON user_linked_accounts(user_id);
CREATE INDEX idx_user_linked_accounts_provider ON user_linked_accounts(provider, status);


-- ============================================================================
-- 2. CONVERSATION & MESSAGE DOMAIN
-- ============================================================================

CREATE TABLE conversations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    created_by      UUID NOT NULL REFERENCES users(id),
    type            conversation_type NOT NULL DEFAULT 'agent_chat',
    status          conversation_status NOT NULL DEFAULT 'active',
    title           TEXT,
    summary         TEXT,                   -- auto-generated, updated by agent
    pinned          BOOLEAN NOT NULL DEFAULT false,
    last_message_at TIMESTAMPTZ,
    message_count   INT NOT NULL DEFAULT 0,
    tags            TEXT[] DEFAULT '{}',
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_conversations_ws       ON conversations(workspace_id);
CREATE INDEX idx_conversations_user     ON conversations(created_by);
CREATE INDEX idx_conversations_last_msg ON conversations(workspace_id, last_message_at DESC);
CREATE INDEX idx_conversations_tags     ON conversations USING GIN(tags);

CREATE TABLE chat_participants (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    participant_type TEXT NOT NULL,          -- 'user' | 'agent'
    user_id         UUID REFERENCES users(id),
    agent_id        UUID,                   -- FK added after agents table
    role            TEXT NOT NULL DEFAULT 'member',  -- owner / member / observer
    joined_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    left_at         TIMESTAMPTZ,
    metadata        JSONB DEFAULT '{}',
    UNIQUE (conversation_id, user_id, agent_id)
);

ALTER TABLE chat_participants
    ADD CONSTRAINT chk_chat_participants_type
    CHECK (participant_type IN ('user', 'agent'));

ALTER TABLE chat_participants
    ADD CONSTRAINT chk_chat_participants_identity
    CHECK (
        (participant_type = 'user' AND user_id IS NOT NULL AND agent_id IS NULL)
        OR
        (participant_type = 'agent' AND agent_id IS NOT NULL AND user_id IS NULL)
    );

CREATE INDEX idx_chat_participants_conv  ON chat_participants(conversation_id);
CREATE INDEX idx_chat_participants_user  ON chat_participants(user_id);
CREATE UNIQUE INDEX uq_chat_participants_user_active
    ON chat_participants(conversation_id, user_id)
    WHERE user_id IS NOT NULL AND left_at IS NULL;
CREATE UNIQUE INDEX uq_chat_participants_agent_active
    ON chat_participants(conversation_id, agent_id)
    WHERE agent_id IS NOT NULL AND left_at IS NULL;

CREATE TABLE messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    request_id      UUID,                   -- FK added after requests table
    parent_id       UUID REFERENCES messages(id),   -- threading
    role            message_role NOT NULL,
    sender_user_id  UUID REFERENCES users(id),
    sender_agent_id UUID,                   -- FK added after agents table
    --
    -- Denormalized text for fast reads / search.
    -- Full structured content lives in message_parts.
    --
    text_preview    TEXT,
    --
    has_widgets     BOOLEAN NOT NULL DEFAULT false,
    has_attachments BOOLEAN NOT NULL DEFAULT false,
    has_tool_calls  BOOLEAN NOT NULL DEFAULT false,
    --
    token_count     INT,
    part_count      INT NOT NULL DEFAULT 0,
    --
    status          TEXT NOT NULL DEFAULT 'visible',  -- visible / deleted / redacted
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (status IN ('visible', 'deleted', 'redacted'))
);

ALTER TABLE messages
    ADD CONSTRAINT chk_messages_sender_role
    CHECK (
        (role IN ('user', 'human_participant') AND sender_user_id IS NOT NULL AND sender_agent_id IS NULL)
        OR
        (role IN ('assistant', 'agent', 'tool') AND sender_agent_id IS NOT NULL AND sender_user_id IS NULL)
        OR
        (role = 'system' AND sender_user_id IS NULL AND sender_agent_id IS NULL)
    );

CREATE INDEX idx_messages_conv          ON messages(conversation_id, created_at);
CREATE INDEX idx_messages_request       ON messages(request_id);
CREATE INDEX idx_messages_sender_user   ON messages(sender_user_id);
CREATE INDEX idx_messages_sender_agent  ON messages(sender_agent_id) WHERE sender_agent_id IS NOT NULL;
CREATE INDEX idx_messages_parent        ON messages(parent_id);

-- ---------- Message parts (content blocks) ----------
-- Separate table: enables partial hydration, streaming appends,
-- independent indexing of tool calls / widget refs.
-- At 10k users JSONB array would suffice, but this scales to 100k+.

CREATE TABLE message_parts (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id      UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    conversation_id UUID NOT NULL,           -- denormalized for partition key
    ordinal         SMALLINT NOT NULL,       -- display ordering
    type            message_part_type NOT NULL,
    --
    -- Text content for text / code / error / thinking / citation parts.
    body            TEXT,
    --
    -- Structured payload for tool_call, tool_result, widget_ref, etc.
    payload         JSONB,
    --
    -- Optional refs
    tool_call_id    UUID,                   -- FK to tool_calls if type = tool_call / tool_result
    widget_id       UUID,                   -- FK to widgets if type = widget_ref
    attachment_id   UUID,                   -- FK to attachments if type = attachment_ref
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_message_parts_msg      ON message_parts(message_id, ordinal);
CREATE INDEX idx_message_parts_conv     ON message_parts(conversation_id, created_at);
CREATE INDEX idx_message_parts_type     ON message_parts(type) WHERE type IN ('tool_call', 'widget_ref');
CREATE INDEX idx_message_parts_tool_call ON message_parts(tool_call_id) WHERE tool_call_id IS NOT NULL;
CREATE INDEX idx_message_parts_widget    ON message_parts(widget_id) WHERE widget_id IS NOT NULL;
CREATE INDEX idx_message_parts_attachment ON message_parts(attachment_id) WHERE attachment_id IS NOT NULL;


-- ============================================================================
-- 3. REQUEST & PROCESSING DOMAIN
-- ============================================================================

-- A request = one user turn → system response cycle.
-- Contains multiple steps (LLM calls, tool calls, agent delegations).
-- Persistent. Survives reload, reconnect, hydration.

CREATE TABLE requests (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id     UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id             UUID NOT NULL REFERENCES users(id),
    --
    -- The user message that triggered this request
    trigger_message_id  UUID REFERENCES messages(id),
    --
    status              request_status NOT NULL DEFAULT 'pending',
    --
    -- Which agent(s) handled this request
    primary_agent_id    UUID,               -- FK added after agents table
    --
    -- Aggregated metrics
    total_steps         INT NOT NULL DEFAULT 0,
    total_tokens_in     INT NOT NULL DEFAULT 0,
    total_tokens_out    INT NOT NULL DEFAULT 0,
    total_duration_ms   INT,
    total_cost_usd      NUMERIC(12,6) DEFAULT 0,
    --
    -- Scope / context hints passed to serving layer
    assets              TEXT[] DEFAULT '{}',
    context_refs        JSONB DEFAULT '{}',  -- { token: "SOL", wallet: "0x...", portfolio_id: ... }
    --
    error_code          TEXT,
    error_message       TEXT,
    --
    metadata            JSONB DEFAULT '{}',
    started_at          TIMESTAMPTZ,
    completed_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_requests_conv          ON requests(conversation_id, created_at DESC);
CREATE INDEX idx_requests_user          ON requests(user_id, created_at DESC);
CREATE INDEX idx_requests_ws            ON requests(workspace_id, created_at DESC);
CREATE INDEX idx_requests_status        ON requests(status) WHERE status NOT IN ('completed', 'failed', 'cancelled');
CREATE INDEX idx_requests_primary_agent ON requests(primary_agent_id) WHERE primary_agent_id IS NOT NULL;

-- Now add FK from messages to requests
ALTER TABLE messages
    ADD CONSTRAINT fk_messages_request FOREIGN KEY (request_id) REFERENCES requests(id);

-- ---------- Request steps ----------
-- Each step = one atomic operation within a request.

CREATE TABLE request_steps (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id      UUID NOT NULL REFERENCES requests(id) ON DELETE CASCADE,
    conversation_id UUID NOT NULL,
    --
    ordinal         SMALLINT NOT NULL,
    type            request_step_type NOT NULL,
    status          request_step_status NOT NULL DEFAULT 'pending',
    --
    -- What produced this step
    agent_id        UUID,
    agent_run_id    UUID,                   -- FK added after agent_runs
    --
    -- LLM-specific
    model           TEXT,
    tokens_in       INT,
    tokens_out      INT,
    --
    -- Tool-specific
    tool_name       TEXT,
    tool_call_id    UUID,
    --
    -- Serving-specific
    serving_endpoint TEXT,
    --
    input_summary   TEXT,                   -- abbreviated for debugging
    output_summary  TEXT,
    --
    duration_ms     INT,
    cost_usd        NUMERIC(12,6),
    --
    error_code      TEXT,
    error_message   TEXT,
    --
    metadata        JSONB DEFAULT '{}',
    started_at      TIMESTAMPTZ,
    completed_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_request_steps_req      ON request_steps(request_id, ordinal);
CREATE INDEX idx_request_steps_agent    ON request_steps(agent_id) WHERE agent_id IS NOT NULL;
CREATE INDEX idx_request_steps_conv     ON request_steps(conversation_id, created_at DESC);

-- ---------- Request records ----------
-- Immutable log of everything that happened. For audit & replay.

CREATE TABLE request_records (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id      UUID NOT NULL REFERENCES requests(id) ON DELETE CASCADE,
    conversation_id UUID NOT NULL,
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    --
    record_type     TEXT NOT NULL,           -- 'llm_response', 'tool_output', 'agent_result', 'error', 'approval', etc.
    ordinal         INT NOT NULL,
    --
    -- Content (text for lightweight, ref for heavy)
    body            TEXT,
    payload_ref     TEXT,                    -- object storage key for large payloads
    payload_size    INT,
    --
    agent_id        UUID,
    step_id         UUID REFERENCES request_steps(id),
    --
    idempotency_key TEXT,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_request_records_req    ON request_records(request_id, ordinal);
CREATE INDEX idx_request_records_conv   ON request_records(conversation_id, created_at);
CREATE UNIQUE INDEX uq_request_records_ws_idempotency
    ON request_records(workspace_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL AND idempotency_key <> '';


-- ============================================================================
-- 4. WIDGET DOMAIN
-- ============================================================================

CREATE TABLE widgets (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    request_id      UUID REFERENCES requests(id),
    message_id      UUID REFERENCES messages(id),
    --
    type            widget_type NOT NULL,
    version         SMALLINT NOT NULL DEFAULT 1,
    --
    -- Lightweight structured data for rendering.
    -- Heavy payloads → payload_ref in object storage.
    title           TEXT,
    data            JSONB DEFAULT '{}',
    payload_ref     TEXT,                   -- object storage key
    --
    -- Scope
    asset           TEXT,                   -- e.g. 'SOL', 'ETH'
    scope_ref       TEXT,                   -- e.g. wallet address, portfolio id
    --
    pinned          BOOLEAN NOT NULL DEFAULT false,
    expired         BOOLEAN NOT NULL DEFAULT false,
    ttl_seconds     INT,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_widgets_conv           ON widgets(conversation_id, created_at DESC);
CREATE INDEX idx_widgets_request        ON widgets(request_id);
CREATE INDEX idx_widgets_type           ON widgets(type);


-- ============================================================================
-- 5. ATTACHMENT / ARTIFACT DOMAIN
-- ============================================================================

-- Metadata only. Binary content → object storage.

CREATE TABLE attachments (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    conversation_id UUID REFERENCES conversations(id),
    message_id      UUID REFERENCES messages(id),
    uploaded_by     UUID REFERENCES users(id),
    --
    filename        TEXT NOT NULL,
    mime_type       TEXT NOT NULL,
    size_bytes      BIGINT NOT NULL,
    checksum_sha256 TEXT,
    --
    storage_key     TEXT NOT NULL,           -- object storage key
    storage_bucket  TEXT NOT NULL DEFAULT 'attachments',
    --
    -- Thumbnail / preview ref
    thumbnail_key   TEXT,
    --
    purpose         TEXT,                    -- 'user_upload', 'agent_output', 'report', 'chart', 'export'
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_attachments_conv       ON attachments(conversation_id);
CREATE INDEX idx_attachments_ws         ON attachments(workspace_id);
CREATE INDEX idx_attachments_msg        ON attachments(message_id);


-- ============================================================================
-- 6. AGENT DOMAIN
-- ============================================================================

CREATE TABLE agents (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    owner_id            UUID NOT NULL REFERENCES users(id),
    --
    name                TEXT NOT NULL,
    slug                TEXT,
    description         TEXT,
    avatar_url          TEXT,
    --
    role                agent_role NOT NULL DEFAULT 'custom',
    status              agent_status NOT NULL DEFAULT 'draft',
    visibility          agent_visibility NOT NULL DEFAULT 'private',
    --
    -- Current active version
    active_version_id   UUID,               -- FK added after agent_versions
    --
    -- Hierarchy (boss / senior)
    parent_agent_id     UUID REFERENCES agents(id),
    hierarchy_level     SMALLINT NOT NULL DEFAULT 0,
    --
    -- Tags & discovery
    tags                TEXT[] DEFAULT '{}',
    topics              TEXT[] DEFAULT '{}',
    --
    -- Denormalized marketplace stats (refreshed by scoring pipeline)
    score_total         NUMERIC(8,4),
    install_count       INT NOT NULL DEFAULT 0,
    fork_count          INT NOT NULL DEFAULT 0,
    like_count          INT NOT NULL DEFAULT 0,
    --
    metadata            JSONB DEFAULT '{}',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    --
    UNIQUE (workspace_id, slug)
);

CREATE INDEX idx_agents_ws              ON agents(workspace_id);
CREATE INDEX idx_agents_owner           ON agents(owner_id);
CREATE INDEX idx_agents_parent          ON agents(parent_agent_id) WHERE parent_agent_id IS NOT NULL;
CREATE INDEX idx_agents_status          ON agents(status, visibility);
CREATE INDEX idx_agents_tags            ON agents USING GIN(tags);
CREATE INDEX idx_agents_topics          ON agents USING GIN(topics);
CREATE INDEX idx_agents_marketplace     ON agents(score_total DESC NULLS LAST)
                                        WHERE visibility = 'marketplace' AND status = 'active';

-- Now add deferred FKs
ALTER TABLE chat_participants
    ADD CONSTRAINT fk_chat_participants_agent FOREIGN KEY (agent_id) REFERENCES agents(id);
ALTER TABLE messages
    ADD CONSTRAINT fk_messages_sender_agent FOREIGN KEY (sender_agent_id) REFERENCES agents(id);
ALTER TABLE requests
    ADD CONSTRAINT fk_requests_primary_agent FOREIGN KEY (primary_agent_id) REFERENCES agents(id);

-- ---------- Agent versions ----------
-- Immutable config snapshots. Active version referenced from agents.active_version_id.

CREATE TABLE agent_versions (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id                UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    version_number          INT NOT NULL,
    --
    system_prompt           TEXT,
    additional_instructions TEXT,
    identity                JSONB DEFAULT '{}',     -- persona definition
    --
    model_preferences       JSONB DEFAULT '{}',     -- { primary: "claude-sonnet-4-20250514", fallback: ... }
    --
    -- Capabilities
    tool_permissions        JSONB DEFAULT '{}',     -- { allowed: [...], denied: [...] }
    wallet_permissions      JSONB DEFAULT '{}',     -- { can_execute: bool, max_usd: ..., allowed_actions: [...] }
    --
    sources                 JSONB DEFAULT '{}',     -- { serving_packs: [...], integrations: [...] }
    chains                  TEXT[] DEFAULT '{}',     -- supported blockchains
    narratives              TEXT[] DEFAULT '{}',
    goals                   JSONB DEFAULT '{}',
    policies                JSONB DEFAULT '{}',     -- risk policies, guardrails
    --
    -- Boss / supervisor config
    supervisor_mode         TEXT,                    -- 'delegator', 'aggregator', 'router'
    child_agent_limits      JSONB DEFAULT '{}',
    delegation_policy       JSONB DEFAULT '{}',
    approval_policy         JSONB DEFAULT '{}',
    aggregation_policy      JSONB DEFAULT '{}',
    --
    -- Budget
    budget                  JSONB DEFAULT '{}',     -- { daily_tokens: ..., monthly_usd: ..., per_run_max: ... }
    --
    changelog               TEXT,
    --
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    --
    UNIQUE (agent_id, version_number)
);

CREATE INDEX idx_agent_versions_agent   ON agent_versions(agent_id, version_number DESC);

-- Add FK from agents to active version
ALTER TABLE agents
    ADD CONSTRAINT fk_agents_active_version FOREIGN KEY (active_version_id)
    REFERENCES agent_versions(id);

-- ---------- Agent runs ----------
-- One run = one trigger → execution cycle.

CREATE TABLE agent_runs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    agent_version_id UUID REFERENCES agent_versions(id),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    conversation_id UUID REFERENCES conversations(id),
    request_id      UUID REFERENCES requests(id),
    --
    trigger_type    agent_run_trigger NOT NULL,
    trigger_ref     TEXT,                   -- schedule_id, event_id, parent_run_id, etc.
    --
    status          agent_run_status NOT NULL DEFAULT 'queued',
    --
    -- Parent run for delegated sub-runs
    parent_run_id   UUID REFERENCES agent_runs(id),
    depth           SMALLINT NOT NULL DEFAULT 0,     -- recursion depth guard
    --
    -- Execution stats
    step_count      INT NOT NULL DEFAULT 0,
    tokens_in       INT NOT NULL DEFAULT 0,
    tokens_out      INT NOT NULL DEFAULT 0,
    tool_call_count INT NOT NULL DEFAULT 0,
    duration_ms     INT,
    cost_usd        NUMERIC(12,6) DEFAULT 0,
    --
    -- Input/output summaries
    input_summary   TEXT,
    output_summary  TEXT,
    --
    error_code      TEXT,
    error_message   TEXT,
    --
    metadata        JSONB DEFAULT '{}',
    queued_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    started_at      TIMESTAMPTZ,
    completed_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_agent_runs_agent       ON agent_runs(agent_id, created_at DESC);
CREATE INDEX idx_agent_runs_ws          ON agent_runs(workspace_id, created_at DESC);
CREATE INDEX idx_agent_runs_conv        ON agent_runs(conversation_id) WHERE conversation_id IS NOT NULL;
CREATE INDEX idx_agent_runs_request     ON agent_runs(request_id) WHERE request_id IS NOT NULL;
CREATE INDEX idx_agent_runs_parent      ON agent_runs(parent_run_id) WHERE parent_run_id IS NOT NULL;
CREATE INDEX idx_agent_runs_active      ON agent_runs(status)
                                        WHERE status IN ('queued', 'running', 'awaiting_tool', 'awaiting_approval');

-- Add FK from request_steps
ALTER TABLE request_steps
    ADD CONSTRAINT fk_request_steps_agent_run FOREIGN KEY (agent_run_id) REFERENCES agent_runs(id);

-- ---------- Agent memory snapshots ----------
-- Persisted state between runs. NOT the chat history — agent-specific working memory.

CREATE TABLE agent_memory_snapshots (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    conversation_id UUID REFERENCES conversations(id),
    --
    snapshot_type   TEXT NOT NULL,           -- 'working', 'long_term', 'portfolio', 'watchlist'
    data            JSONB NOT NULL,
    data_ref        TEXT,                    -- object storage key for large snapshots
    --
    version         INT NOT NULL DEFAULT 1,
    --
    valid_from      TIMESTAMPTZ NOT NULL DEFAULT now(),
    valid_to        TIMESTAMPTZ,            -- NULL = current
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_agent_memory_agent     ON agent_memory_snapshots(agent_id, snapshot_type, valid_from DESC);
CREATE INDEX idx_agent_memory_current   ON agent_memory_snapshots(agent_id, snapshot_type)
                                        WHERE valid_to IS NULL;

-- ---------- Agent score snapshots ----------
-- Materialized by scoring pipeline. Versioned. Never written by hot path.

CREATE TABLE agent_score_snapshots (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id            UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    --
    score_total         NUMERIC(8,4),
    roi_score           NUMERIC(8,4),
    reliability_score   NUMERIC(8,4),
    risk_score          NUMERIC(8,4),
    usage_score         NUMERIC(8,4),
    community_score     NUMERIC(8,4),
    --
    win_rate            NUMERIC(6,4),
    avg_latency_ms      INT,
    avg_cost_usd        NUMERIC(10,6),
    --
    -- Inputs
    total_runs          INT NOT NULL DEFAULT 0,
    total_successes     INT NOT NULL DEFAULT 0,
    total_failures      INT NOT NULL DEFAULT 0,
    total_tokens        BIGINT NOT NULL DEFAULT 0,
    total_revenue_usd   NUMERIC(14,4) DEFAULT 0,
    --
    scoring_model       TEXT,                -- version of scoring algorithm
    period_start        TIMESTAMPTZ,
    period_end          TIMESTAMPTZ,
    --
    computed_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    metadata            JSONB DEFAULT '{}',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_agent_scores_agent     ON agent_score_snapshots(agent_id, computed_at DESC);

-- ---------- Agent marketplace profiles ----------

CREATE TABLE agent_marketplace_profiles (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL UNIQUE REFERENCES agents(id) ON DELETE CASCADE,
    --
    display_name    TEXT NOT NULL,
    tagline         TEXT,
    description     TEXT,
    cover_image_url TEXT,
    --
    category        TEXT,
    subcategory     TEXT,
    --
    pricing_model   TEXT NOT NULL DEFAULT 'free',   -- 'free', 'per_run', 'subscription', 'revenue_share'
    price_usd       NUMERIC(10,4),
    revenue_share_pct NUMERIC(5,2),
    --
    featured        BOOLEAN NOT NULL DEFAULT false,
    verified        BOOLEAN NOT NULL DEFAULT false,
    --
    -- Denormalized from agent + scores
    install_count   INT NOT NULL DEFAULT 0,
    fork_count      INT NOT NULL DEFAULT 0,
    like_count      INT NOT NULL DEFAULT 0,
    avg_rating      NUMERIC(3,2),
    review_count    INT NOT NULL DEFAULT 0,
    --
    listed_at       TIMESTAMPTZ,
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_marketplace_category   ON agent_marketplace_profiles(category, avg_rating DESC NULLS LAST);
CREATE INDEX idx_marketplace_featured   ON agent_marketplace_profiles(featured, install_count DESC)
                                        WHERE featured = true;

-- ---------- Agent forks / copies ----------

CREATE TABLE agent_forks (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_agent_id UUID NOT NULL REFERENCES agents(id),
    forked_agent_id UUID NOT NULL REFERENCES agents(id),
    forked_by       UUID NOT NULL REFERENCES users(id),
    source_version  INT,
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_agent_forks_source     ON agent_forks(source_agent_id);

-- ---------- Agent installs / subscriptions ----------

CREATE TABLE agent_installs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id),
    --
    status          TEXT NOT NULL DEFAULT 'active',  -- active / uninstalled / expired
    installed_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    uninstalled_at  TIMESTAMPTZ,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    --
    UNIQUE (agent_id, workspace_id)
);

CREATE INDEX idx_agent_installs_agent   ON agent_installs(agent_id);
CREATE INDEX idx_agent_installs_ws      ON agent_installs(workspace_id);


-- ============================================================================
-- 7. TOOL CALL DOMAIN
-- ============================================================================

CREATE TABLE tool_calls (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id      UUID REFERENCES requests(id),
    agent_run_id    UUID REFERENCES agent_runs(id),
    step_id         UUID REFERENCES request_steps(id),
    conversation_id UUID NOT NULL,
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    --
    tool_name       TEXT NOT NULL,
    tool_version    TEXT,
    --
    input           JSONB,
    input_ref       TEXT,                   -- object storage for large inputs
    --
    output          JSONB,
    output_ref      TEXT,                   -- object storage for large outputs
    output_error    TEXT,
    --
    status          TEXT NOT NULL DEFAULT 'pending',  -- pending / running / completed / failed / timeout
    --
    duration_ms     INT,
    tokens_consumed INT,
    cost_usd        NUMERIC(12,6),
    --
    idempotency_key TEXT,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at    TIMESTAMPTZ
);

ALTER TABLE tool_calls
    ADD CONSTRAINT chk_tool_calls_status
    CHECK (status IN ('pending', 'running', 'completed', 'failed', 'timeout'));

CREATE INDEX idx_tool_calls_request     ON tool_calls(request_id);
CREATE INDEX idx_tool_calls_agent_run   ON tool_calls(agent_run_id);
CREATE INDEX idx_tool_calls_conv        ON tool_calls(conversation_id, created_at DESC);
CREATE INDEX idx_tool_calls_tool        ON tool_calls(tool_name, created_at DESC);
CREATE UNIQUE INDEX uq_tool_calls_ws_idempotency
    ON tool_calls(workspace_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL AND idempotency_key <> '';


-- ============================================================================
-- 8. LLM TRANSACTION DOMAIN
-- ============================================================================

CREATE TABLE llm_transactions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id      UUID REFERENCES requests(id),
    agent_run_id    UUID REFERENCES agent_runs(id),
    step_id         UUID REFERENCES request_steps(id),
    conversation_id UUID,
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id),
    --
    model           TEXT NOT NULL,
    provider        TEXT NOT NULL DEFAULT 'anthropic',   -- anthropic / openai / local
    --
    tokens_in       INT NOT NULL DEFAULT 0,
    tokens_out      INT NOT NULL DEFAULT 0,
    tokens_cache_read INT NOT NULL DEFAULT 0,
    tokens_cache_write INT NOT NULL DEFAULT 0,
    --
    cost_usd        NUMERIC(12,6) NOT NULL DEFAULT 0,
    --
    latency_ms      INT,
    status          TEXT NOT NULL DEFAULT 'completed',   -- completed / failed / timeout / rate_limited
    error_code      TEXT,
    --
    -- For cost attribution
    purpose         TEXT,                    -- 'user_chat', 'agent_run', 'scoring', 'digest', 'alert'
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE llm_transactions
    ADD CONSTRAINT chk_llm_transactions_status
    CHECK (status IN ('completed', 'failed', 'timeout', 'rate_limited'));

ALTER TABLE llm_transactions
    ADD CONSTRAINT chk_llm_transactions_purpose
    CHECK (purpose IS NULL OR purpose IN ('user_chat', 'agent_run', 'scoring', 'digest', 'alert'));

CREATE INDEX idx_llm_tx_ws              ON llm_transactions(workspace_id, created_at DESC);
CREATE INDEX idx_llm_tx_user            ON llm_transactions(user_id, created_at DESC);
CREATE INDEX idx_llm_tx_request         ON llm_transactions(request_id);
CREATE INDEX idx_llm_tx_agent_run       ON llm_transactions(agent_run_id);
CREATE INDEX idx_llm_tx_model           ON llm_transactions(model, created_at DESC);
CREATE INDEX idx_llm_tx_conv            ON llm_transactions(conversation_id, created_at DESC)
                                        WHERE conversation_id IS NOT NULL;


-- ============================================================================
-- 9. BILLING DOMAIN
-- ============================================================================

CREATE TABLE billing_ledger (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id),
    user_id         UUID REFERENCES users(id),
    --
    event_type      billing_event_type NOT NULL,
    direction       ledger_direction NOT NULL,
    --
    amount_usd      NUMERIC(14,6) NOT NULL,
    balance_after   NUMERIC(14,6),
    --
    -- Attribution
    reference_type  TEXT,                    -- 'llm_transaction', 'agent_run', 'subscription', 'topup'
    reference_id    UUID,
    --
    description     TEXT,
    --
    idempotency_key TEXT,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_billing_ws             ON billing_ledger(workspace_id, created_at DESC);
CREATE INDEX idx_billing_user           ON billing_ledger(user_id, created_at DESC);
CREATE INDEX idx_billing_type           ON billing_ledger(event_type, created_at DESC);
CREATE UNIQUE INDEX uq_billing_ws_idempotency
    ON billing_ledger(workspace_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL AND idempotency_key <> '';


-- ============================================================================
-- 10. ALERT DOMAIN
-- ============================================================================

CREATE TABLE alert_rules (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    created_by      UUID NOT NULL REFERENCES users(id),
    agent_id        UUID REFERENCES agents(id),
    --
    name            TEXT NOT NULL,
    description     TEXT,
    --
    -- Condition definition
    condition_type  TEXT NOT NULL,           -- 'price', 'whale_move', 'indicator', 'holder_change', 'pattern', 'custom'
    condition       JSONB NOT NULL,          -- { asset: "SOL", operator: ">", threshold: 200, ... }
    --
    severity        alert_severity NOT NULL DEFAULT 'info',
    status          alert_status NOT NULL DEFAULT 'active',
    --
    -- Delivery
    channels        notification_channel[] DEFAULT '{in_app}',
    --
    -- Throttle
    cooldown_seconds INT DEFAULT 3600,
    max_fires_per_day INT DEFAULT 10,
    --
    last_triggered_at TIMESTAMPTZ,
    trigger_count   INT NOT NULL DEFAULT 0,
    --
    expires_at      TIMESTAMPTZ,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_alerts_ws              ON alert_rules(workspace_id);
CREATE INDEX idx_alerts_status          ON alert_rules(status) WHERE status = 'active';
CREATE INDEX idx_alerts_agent           ON alert_rules(agent_id) WHERE agent_id IS NOT NULL;

-- ---------- Alert history ----------

CREATE TABLE alert_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    alert_rule_id   UUID NOT NULL REFERENCES alert_rules(id) ON DELETE CASCADE,
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    conversation_id UUID REFERENCES conversations(id),
    --
    severity        alert_severity NOT NULL,
    title           TEXT,
    body            TEXT,
    data            JSONB DEFAULT '{}',     -- snapshot of condition match
    --
    channels_sent   notification_channel[] DEFAULT '{}',
    --
    metadata        JSONB DEFAULT '{}',
    triggered_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_alert_events_rule      ON alert_events(alert_rule_id, triggered_at DESC);
CREATE INDEX idx_alert_events_ws        ON alert_events(workspace_id, triggered_at DESC);


-- ============================================================================
-- 11. WALLET & EXECUTION DOMAIN
-- ============================================================================

-- Wallet bindings: user/agent ↔ external wallet.
-- Signing keys / secrets NEVER stored here. Only identity + permissions + refs.

CREATE TABLE wallet_bindings (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         UUID REFERENCES users(id),
    agent_id        UUID REFERENCES agents(id),
    --
    label           TEXT,
    wallet_type     wallet_type NOT NULL,
    chain           TEXT NOT NULL,               -- 'ethereum', 'solana', 'base', 'bsc', 'bitcoin'
    address         TEXT NOT NULL,
    --
    is_primary      BOOLEAN NOT NULL DEFAULT false,
    verified        BOOLEAN NOT NULL DEFAULT false,
    --
    -- Permissions & policies
    permissions     JSONB DEFAULT '{}',          -- { can_execute: true, max_usd_per_tx: 1000, ... }
    risk_policies   JSONB DEFAULT '{}',          -- { require_approval_above: 500, block_bridges: false, ... }
    rate_limits     JSONB DEFAULT '{}',          -- { max_tx_per_hour: 10, max_usd_per_day: 5000 }
    --
    -- Kill-switch
    execution_enabled BOOLEAN NOT NULL DEFAULT false,
    kill_switch     BOOLEAN NOT NULL DEFAULT false,
    --
    -- Latest state snapshot ref (actual balances in serving layer / lakehouse)
    last_balance_ref TEXT,                       -- serving layer endpoint or cache key
    last_sync_at    TIMESTAMPTZ,
    --
    status          TEXT NOT NULL DEFAULT 'active',  -- active / disconnected / revoked
    --
    metadata        JSONB DEFAULT '{}',
    connected_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    --
    UNIQUE (workspace_id, chain, address)
);

ALTER TABLE wallet_bindings
    ADD CONSTRAINT chk_wallet_bindings_status
    CHECK (status IN ('active', 'disconnected', 'revoked'));

CREATE INDEX idx_wallets_ws             ON wallet_bindings(workspace_id);
CREATE INDEX idx_wallets_user           ON wallet_bindings(user_id) WHERE user_id IS NOT NULL;
CREATE INDEX idx_wallets_agent          ON wallet_bindings(agent_id) WHERE agent_id IS NOT NULL;
CREATE INDEX idx_wallets_chain          ON wallet_bindings(chain, address);

-- ---------- Execution intents ----------
-- An intent = "I want to do X" before it becomes an action.
-- Captures the full approval / simulation / execution lifecycle.

CREATE TABLE execution_intents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id),
    conversation_id UUID REFERENCES conversations(id),
    request_id      UUID REFERENCES requests(id),
    agent_id        UUID REFERENCES agents(id),
    agent_run_id    UUID REFERENCES agent_runs(id),
    user_id         UUID NOT NULL REFERENCES users(id),
    wallet_id       UUID NOT NULL REFERENCES wallet_bindings(id),
    --
    intent_type     execution_action_type NOT NULL,
    status          execution_intent_status NOT NULL DEFAULT 'draft',
    --
    -- What to do
    chain           TEXT NOT NULL,
    asset_in        TEXT,                        -- token / contract
    asset_out       TEXT,
    amount_in       NUMERIC(36,18),
    amount_out_est  NUMERIC(36,18),
    --
    -- Pricing / slippage
    price_ref       JSONB DEFAULT '{}',          -- { price_usd: ..., source: 'serving', timestamp: ... }
    slippage_bps    INT,
    --
    -- Simulation
    simulation_result JSONB DEFAULT '{}',
    simulated_at    TIMESTAMPTZ,
    --
    -- Approval
    requires_approval BOOLEAN NOT NULL DEFAULT true,
    approved_by     UUID REFERENCES users(id),
    approved_at     TIMESTAMPTZ,
    rejection_reason TEXT,
    --
    -- Risk
    risk_check      JSONB DEFAULT '{}',          -- { passed: true, checks: [...] }
    --
    expires_at      TIMESTAMPTZ,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_exec_intents_ws        ON execution_intents(workspace_id, created_at DESC);
CREATE INDEX idx_exec_intents_wallet    ON execution_intents(wallet_id, created_at DESC);
CREATE INDEX idx_exec_intents_conv      ON execution_intents(conversation_id) WHERE conversation_id IS NOT NULL;
CREATE INDEX idx_exec_intents_status    ON execution_intents(status)
                                        WHERE status NOT IN ('completed', 'failed', 'rejected', 'expired');

-- ---------- Execution actions ----------
-- Actual on-chain / exchange actions. Immutable record.

CREATE TABLE execution_actions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    intent_id       UUID NOT NULL REFERENCES execution_intents(id),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    wallet_id       UUID NOT NULL REFERENCES wallet_bindings(id),
    --
    action_type     execution_action_type NOT NULL,
    chain           TEXT NOT NULL,
    --
    -- Tx details
    tx_hash         TEXT,
    block_number    BIGINT,
    --
    -- Actual amounts
    amount_in       NUMERIC(36,18),
    amount_out      NUMERIC(36,18),
    fee_native      NUMERIC(36,18),
    fee_usd         NUMERIC(14,6),
    --
    status          TEXT NOT NULL DEFAULT 'pending',  -- pending / submitted / confirmed / failed / reverted
    --
    error_code      TEXT,
    error_message   TEXT,
    --
    -- Provider / DEX / venue
    venue           TEXT,                        -- 'jupiter', 'uniswap', 'hyperliquid', etc.
    route           JSONB DEFAULT '{}',          -- routing path
    --
    submitted_at    TIMESTAMPTZ,
    confirmed_at    TIMESTAMPTZ,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE execution_actions
    ADD CONSTRAINT chk_execution_actions_status
    CHECK (status IN ('pending', 'submitted', 'confirmed', 'failed', 'reverted'));

CREATE INDEX idx_exec_actions_intent    ON execution_actions(intent_id);
CREATE INDEX idx_exec_actions_wallet    ON execution_actions(wallet_id, created_at DESC);
CREATE INDEX idx_exec_actions_tx        ON execution_actions(tx_hash) WHERE tx_hash IS NOT NULL;

-- ---------- Portfolio snapshot refs ----------
-- Lightweight refs to serving-layer / lakehouse portfolio states.
-- Actual holdings data lives in serving layer; this tracks when snapshots were taken.

CREATE TABLE portfolio_snapshot_refs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id),
    wallet_id       UUID REFERENCES wallet_bindings(id),
    --
    snapshot_type   TEXT NOT NULL DEFAULT 'full',     -- 'full', 'delta', 'positions_only'
    --
    -- Ref to actual data
    serving_ref     TEXT,                        -- serving layer cache key
    storage_ref     TEXT,                        -- object storage / lakehouse key
    --
    -- Summary for quick display
    total_value_usd NUMERIC(18,4),
    position_count  INT,
    chain_summary   JSONB DEFAULT '{}',          -- { ethereum: { value: ..., positions: ... }, ... }
    --
    computed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_portfolio_refs_user    ON portfolio_snapshot_refs(user_id, computed_at DESC);
CREATE INDEX idx_portfolio_refs_wallet  ON portfolio_snapshot_refs(wallet_id, computed_at DESC)
                                        WHERE wallet_id IS NOT NULL;


-- ============================================================================
-- 12. SCHEDULE DOMAIN
-- ============================================================================

CREATE TABLE schedules (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    owner_id        UUID NOT NULL REFERENCES users(id),
    --
    -- What this schedule triggers
    target_type     TEXT NOT NULL,                -- 'agent_run', 'digest', 'alert_check', 'portfolio_sync', 'report'
    target_id       UUID,                        -- agent_id, alert_rule_id, etc.
    --
    name            TEXT,
    description     TEXT,
    --
    -- Schedule definition
    cron_expression TEXT,                        -- e.g. '0 9 * * *'
    timezone        TEXT DEFAULT 'UTC',
    interval_seconds INT,                        -- alternative: fixed interval
    --
    -- Constraints
    max_runs_per_day INT,
    max_concurrent  INT DEFAULT 1,
    --
    status          TEXT NOT NULL DEFAULT 'active',  -- active / paused / expired / deleted
    --
    last_run_at     TIMESTAMPTZ,
    next_run_at     TIMESTAMPTZ,
    run_count       INT NOT NULL DEFAULT 0,
    failure_count   INT NOT NULL DEFAULT 0,
    --
    expires_at      TIMESTAMPTZ,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE schedules
    ADD CONSTRAINT chk_schedules_status
    CHECK (status IN ('active', 'paused', 'expired', 'deleted'));

CREATE INDEX idx_schedules_ws           ON schedules(workspace_id);
CREATE INDEX idx_schedules_target       ON schedules(target_type, target_id);
CREATE INDEX idx_schedules_next_run     ON schedules(next_run_at)
                                        WHERE status = 'active';


-- ============================================================================
-- 13. NOTIFICATION DOMAIN
-- ============================================================================

CREATE TABLE notifications (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id),
    --
    channel         notification_channel NOT NULL DEFAULT 'in_app',
    --
    title           TEXT NOT NULL,
    body            TEXT,
    --
    -- Source attribution
    source_type     TEXT,                        -- 'alert', 'agent', 'execution', 'system', 'billing'
    source_id       UUID,
    --
    -- Link
    action_url      TEXT,
    conversation_id UUID REFERENCES conversations(id),
    --
    status          notification_status NOT NULL DEFAULT 'pending',
    --
    priority        SMALLINT NOT NULL DEFAULT 0, -- 0=normal, 1=high, 2=urgent
    --
    read_at         TIMESTAMPTZ,
    sent_at         TIMESTAMPTZ,
    delivered_at    TIMESTAMPTZ,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_notifications_user     ON notifications(user_id, created_at DESC);
CREATE INDEX idx_notifications_unread   ON notifications(user_id, status)
                                        WHERE status NOT IN ('read');
CREATE INDEX idx_notifications_source   ON notifications(source_type, source_id);
CREATE INDEX idx_notifications_ws       ON notifications(workspace_id, created_at DESC);


-- ============================================================================
-- 14. INTEGRATION DOMAIN
-- ============================================================================

CREATE TABLE integrations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id),
    --
    type            integration_type NOT NULL,
    name            TEXT NOT NULL,
    --
    -- Connection state (secrets stored in vault, not here)
    status          integration_status NOT NULL DEFAULT 'active',
    --
    -- External identity
    external_id     TEXT,
    external_name   TEXT,
    --
    -- Config
    config          JSONB DEFAULT '{}',         -- non-sensitive settings
    capabilities    JSONB DEFAULT '{}',         -- { can_read: true, can_write: false, ... }
    --
    -- Tokens / keys ref (vault path, NOT actual secrets)
    credentials_ref TEXT,
    --
    -- Rate limits
    rate_limits     JSONB DEFAULT '{}',
    --
    last_used_at    TIMESTAMPTZ,
    last_error      TEXT,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_integrations_ws        ON integrations(workspace_id);
CREATE INDEX idx_integrations_type      ON integrations(type, status);


-- ============================================================================
-- 15. TAG & TOPIC DOMAIN
-- ============================================================================

-- Tags: user-created or auto-generated labels.
-- Topics: curated taxonomy nodes (can be hierarchical).

CREATE TABLE tags (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID REFERENCES workspaces(id) ON DELETE CASCADE,  -- NULL = global
    name            TEXT NOT NULL,
    slug            TEXT NOT NULL,
    category        TEXT,                        -- 'user', 'auto', 'strategy', 'risk', 'source', 'asset'
    color           TEXT,
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (workspace_id, slug)
);

CREATE INDEX idx_tags_ws                ON tags(workspace_id);
CREATE INDEX idx_tags_name              ON tags USING GIN(name gin_trgm_ops);

CREATE TABLE topics (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    parent_id       UUID REFERENCES topics(id),
    name            TEXT NOT NULL,
    slug            TEXT UNIQUE NOT NULL,
    description     TEXT,
    --
    -- Hierarchy
    level           SMALLINT NOT NULL DEFAULT 0, -- 0=root, 1=subtopic, 2=narrative
    path            TEXT,                        -- materialized path: 'defi/lending/aave'
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_topics_parent          ON topics(parent_id);
CREATE INDEX idx_topics_path            ON topics(path);
CREATE INDEX idx_topics_name            ON topics USING GIN(name gin_trgm_ops);

-- ---------- Entity-tag and entity-topic link tables ----------
-- Polymorphic: entity_type + entity_id pattern.

CREATE TABLE entity_tags (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tag_id          UUID NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    entity_type     TEXT NOT NULL,               -- 'conversation', 'message', 'agent', 'request', 'wallet'
    entity_id       UUID NOT NULL,
    --
    source          TEXT DEFAULT 'manual',        -- 'manual', 'auto', 'agent', 'system'
    confidence      NUMERIC(4,3),                -- for auto-tags
    --
    created_by      UUID REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    --
    UNIQUE (tag_id, entity_type, entity_id)
);

CREATE INDEX idx_entity_tags_entity     ON entity_tags(entity_type, entity_id);
CREATE INDEX idx_entity_tags_tag        ON entity_tags(tag_id);

CREATE TABLE entity_topics (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    topic_id        UUID NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    entity_type     TEXT NOT NULL,
    entity_id       UUID NOT NULL,
    --
    relevance       NUMERIC(4,3),
    source          TEXT DEFAULT 'manual',
    --
    created_by      UUID REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    --
    UNIQUE (topic_id, entity_type, entity_id)
);

CREATE INDEX idx_entity_topics_entity   ON entity_topics(entity_type, entity_id);
CREATE INDEX idx_entity_topics_topic    ON entity_topics(topic_id);


-- ============================================================================
-- 16. AUDIO ASSET DOMAIN
-- ============================================================================

-- Audio is first-class. Metadata here, binary in object storage.

CREATE TABLE audio_assets (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    message_id      UUID REFERENCES messages(id),
    --
    purpose         TEXT NOT NULL,                -- 'voice_input', 'tts_response', 'voice_note'
    --
    -- Storage
    storage_key     TEXT NOT NULL,
    storage_bucket  TEXT NOT NULL DEFAULT 'audio',
    --
    -- Audio metadata
    duration_ms     INT,
    mime_type       TEXT NOT NULL,
    size_bytes      BIGINT NOT NULL,
    sample_rate     INT,
    channels        SMALLINT,
    --
    -- STT
    transcript      TEXT,
    transcript_lang TEXT,
    stt_provider    TEXT,
    stt_model       TEXT,
    stt_confidence  NUMERIC(4,3),
    stt_status      TEXT DEFAULT 'pending',      -- pending / processing / completed / failed
    --
    -- TTS (if generated)
    tts_provider    TEXT,
    tts_model       TEXT,
    tts_voice       TEXT,
    --
    -- Translation
    translation     TEXT,
    translation_lang TEXT,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE audio_assets
    ADD CONSTRAINT chk_audio_assets_purpose
    CHECK (purpose IN ('voice_input', 'tts_response', 'voice_note'));

ALTER TABLE audio_assets
    ADD CONSTRAINT chk_audio_assets_stt_status
    CHECK (stt_status IN ('pending', 'processing', 'completed', 'failed'));

CREATE INDEX idx_audio_msg              ON audio_assets(message_id) WHERE message_id IS NOT NULL;
CREATE INDEX idx_audio_ws               ON audio_assets(workspace_id, created_at DESC);


-- ============================================================================
-- 17. AUDIT DOMAIN
-- ============================================================================

CREATE TABLE audit_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    UUID,
    user_id         UUID,
    agent_id        UUID,
    --
    category        audit_category NOT NULL,
    action          TEXT NOT NULL,               -- 'create', 'update', 'delete', 'execute', 'approve', 'reject', 'login', etc.
    --
    -- What was affected
    entity_type     TEXT NOT NULL,               -- 'conversation', 'agent', 'wallet_binding', 'execution_intent', etc.
    entity_id       UUID,
    --
    -- Change details
    description     TEXT,
    changes         JSONB DEFAULT '{}',          -- { field: { old: ..., new: ... }, ... }
    --
    -- Context
    request_id      UUID,
    conversation_id UUID,
    ip_address      INET,
    user_agent      TEXT,
    --
    severity        TEXT DEFAULT 'info',          -- info / warning / critical
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE audit_events
    ADD CONSTRAINT chk_audit_events_severity
    CHECK (severity IN ('info', 'warning', 'critical'));

-- Audit is append-only, high-volume. Partition by month for retention.
-- (Partitioning DDL below in section 19.)

CREATE INDEX idx_audit_ws               ON audit_events(workspace_id, created_at DESC);
CREATE INDEX idx_audit_user             ON audit_events(user_id, created_at DESC) WHERE user_id IS NOT NULL;
CREATE INDEX idx_audit_entity           ON audit_events(entity_type, entity_id);
CREATE INDEX idx_audit_category         ON audit_events(category, created_at DESC);


-- ============================================================================
-- 18. AGENT REWARD / ECONOMICS DOMAIN
-- ============================================================================

CREATE TABLE agent_rewards (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    --
    event_type      TEXT NOT NULL,               -- 'run_completion', 'install_fee', 'revenue_share', 'tip', 'bonus'
    --
    amount          NUMERIC(18,8) NOT NULL,
    currency        TEXT NOT NULL DEFAULT 'USD', -- 'USD', 'RXAI', 'SOL', 'USDC'
    --
    -- Attribution
    reference_type  TEXT,                        -- 'agent_run', 'install', 'subscription'
    reference_id    UUID,
    --
    -- Settlement
    settlement_status TEXT NOT NULL DEFAULT 'pending', -- pending / settled / failed / voided
    settled_at      TIMESTAMPTZ,
    settlement_tx   TEXT,                        -- tx hash if on-chain
    --
    idempotency_key TEXT,
    --
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE agent_rewards
    ADD CONSTRAINT chk_agent_rewards_event_type
    CHECK (event_type IN ('run_completion', 'install_fee', 'revenue_share', 'tip', 'bonus'));

ALTER TABLE agent_rewards
    ADD CONSTRAINT chk_agent_rewards_settlement_status
    CHECK (settlement_status IN ('pending', 'settled', 'failed', 'voided'));

CREATE INDEX idx_rewards_agent          ON agent_rewards(agent_id, created_at DESC);
CREATE INDEX idx_rewards_settlement     ON agent_rewards(settlement_status)
                                        WHERE settlement_status = 'pending';
CREATE UNIQUE INDEX uq_agent_rewards_ws_idempotency
    ON agent_rewards(workspace_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL AND idempotency_key <> '';

-- ---------- Agent ranking (materialized by pipeline) ----------

CREATE TABLE agent_rankings (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    --
    ranking_type    TEXT NOT NULL,               -- 'global', 'category', 'workspace', 'chain'
    ranking_scope   TEXT,                        -- category name, chain name, workspace_id
    --
    rank            INT NOT NULL,
    score           NUMERIC(8,4),
    --
    period          TEXT NOT NULL,               -- 'all_time', 'monthly', 'weekly', 'daily'
    period_start    TIMESTAMPTZ,
    period_end      TIMESTAMPTZ,
    --
    computed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    --
    UNIQUE (agent_id, ranking_type, ranking_scope, period)
);

CREATE INDEX idx_rankings_type          ON agent_rankings(ranking_type, ranking_scope, rank);

-- Resolve deferred references from message_parts after dependent tables exist
ALTER TABLE message_parts
    ADD CONSTRAINT fk_message_parts_tool_call
    FOREIGN KEY (tool_call_id) REFERENCES tool_calls(id) ON DELETE SET NULL;

ALTER TABLE message_parts
    ADD CONSTRAINT fk_message_parts_widget
    FOREIGN KEY (widget_id) REFERENCES widgets(id) ON DELETE SET NULL;

ALTER TABLE message_parts
    ADD CONSTRAINT fk_message_parts_attachment
    FOREIGN KEY (attachment_id) REFERENCES attachments(id) ON DELETE SET NULL;

-- Tighten conversation scoping on denormalized conversation_id columns.
ALTER TABLE request_steps
    ADD CONSTRAINT fk_request_steps_conversation
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE;

ALTER TABLE request_records
    ADD CONSTRAINT fk_request_records_conversation
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE;

ALTER TABLE tool_calls
    ADD CONSTRAINT fk_tool_calls_conversation
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE;

ALTER TABLE llm_transactions
    ADD CONSTRAINT fk_llm_transactions_conversation
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE SET NULL;


-- ============================================================================
-- 18A. OPERATIONAL HARDENING
-- ============================================================================

-- Keep `updated_at` coherent across mutable tables.
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_workspaces_updated_at
    BEFORE UPDATE ON workspaces FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_workspace_members_updated_at
    BEFORE UPDATE ON workspace_members FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_user_linked_accounts_updated_at
    BEFORE UPDATE ON user_linked_accounts FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_conversations_updated_at
    BEFORE UPDATE ON conversations FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_messages_updated_at
    BEFORE UPDATE ON messages FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_requests_updated_at
    BEFORE UPDATE ON requests FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_widgets_updated_at
    BEFORE UPDATE ON widgets FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_agents_updated_at
    BEFORE UPDATE ON agents FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_agent_marketplace_profiles_updated_at
    BEFORE UPDATE ON agent_marketplace_profiles FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_alert_rules_updated_at
    BEFORE UPDATE ON alert_rules FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_wallet_bindings_updated_at
    BEFORE UPDATE ON wallet_bindings FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_execution_intents_updated_at
    BEFORE UPDATE ON execution_intents FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_schedules_updated_at
    BEFORE UPDATE ON schedules FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_integrations_updated_at
    BEFORE UPDATE ON integrations FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Append-only guards for immutable ledgers/audit logs.
CREATE OR REPLACE FUNCTION forbid_update_delete()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'append-only table: % does not allow %', TG_TABLE_NAME, TG_OP;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_audit_events_append_only
    BEFORE UPDATE OR DELETE ON audit_events
    FOR EACH ROW EXECUTE FUNCTION forbid_update_delete();
CREATE TRIGGER trg_billing_ledger_append_only
    BEFORE UPDATE OR DELETE ON billing_ledger
    FOR EACH ROW EXECUTE FUNCTION forbid_update_delete();
CREATE TRIGGER trg_llm_transactions_append_only
    BEFORE UPDATE OR DELETE ON llm_transactions
    FOR EACH ROW EXECUTE FUNCTION forbid_update_delete();
CREATE TRIGGER trg_request_records_append_only
    BEFORE UPDATE OR DELETE ON request_records
    FOR EACH ROW EXECUTE FUNCTION forbid_update_delete();
CREATE TRIGGER trg_execution_actions_append_only
    BEFORE UPDATE OR DELETE ON execution_actions
    FOR EACH ROW EXECUTE FUNCTION forbid_update_delete();


-- ============================================================================
-- 18B. RLS BASELINE (MULTI-TENANT ISOLATION)
-- ============================================================================

-- Application must set: SET app.current_workspace_id = '<workspace_uuid>'

ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_conversations_workspace_isolation ON conversations
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE requests ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_requests_workspace_isolation ON requests
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE request_records ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_request_records_workspace_isolation ON request_records
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE agents ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_agents_workspace_isolation ON agents
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE agent_runs ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_agent_runs_workspace_isolation ON agent_runs
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE tool_calls ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_tool_calls_workspace_isolation ON tool_calls
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE llm_transactions ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_llm_transactions_workspace_isolation ON llm_transactions
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE billing_ledger ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_billing_ledger_workspace_isolation ON billing_ledger
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE wallet_bindings ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_wallet_bindings_workspace_isolation ON wallet_bindings
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE execution_intents ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_execution_intents_workspace_isolation ON execution_intents
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE execution_actions ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_execution_actions_workspace_isolation ON execution_actions
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_notifications_workspace_isolation ON notifications
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE attachments ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_attachments_workspace_isolation ON attachments
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_messages_workspace_isolation ON messages
    USING (
        EXISTS (
            SELECT 1
            FROM conversations c
            WHERE c.id = messages.conversation_id
              AND c.workspace_id = current_setting('app.current_workspace_id', true)::uuid
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM conversations c
            WHERE c.id = messages.conversation_id
              AND c.workspace_id = current_setting('app.current_workspace_id', true)::uuid
        )
    );

ALTER TABLE message_parts ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_message_parts_workspace_isolation ON message_parts
    USING (
        EXISTS (
            SELECT 1
            FROM conversations c
            WHERE c.id = message_parts.conversation_id
              AND c.workspace_id = current_setting('app.current_workspace_id', true)::uuid
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM conversations c
            WHERE c.id = message_parts.conversation_id
              AND c.workspace_id = current_setting('app.current_workspace_id', true)::uuid
        )
    );

ALTER TABLE chat_participants ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_chat_participants_workspace_isolation ON chat_participants
    USING (
        EXISTS (
            SELECT 1
            FROM conversations c
            WHERE c.id = chat_participants.conversation_id
              AND c.workspace_id = current_setting('app.current_workspace_id', true)::uuid
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM conversations c
            WHERE c.id = chat_participants.conversation_id
              AND c.workspace_id = current_setting('app.current_workspace_id', true)::uuid
        )
    );

ALTER TABLE audio_assets ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_audio_assets_workspace_isolation ON audio_assets
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE alert_rules ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_alert_rules_workspace_isolation ON alert_rules
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE alert_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_alert_events_workspace_isolation ON alert_events
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);

ALTER TABLE agent_rewards ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_agent_rewards_workspace_isolation ON agent_rewards
    USING (workspace_id = current_setting('app.current_workspace_id', true)::uuid)
    WITH CHECK (workspace_id = current_setting('app.current_workspace_id', true)::uuid);


-- ============================================================================
-- 19. PARTITIONING STRATEGY (100k+ preparation)
-- ============================================================================
-- These are the high-volume tables that WILL need partitioning.
-- At 10k stage: optional. At 100k: mandatory.
--
-- Strategy: RANGE partition by created_at (monthly).
-- For now, we define them as regular tables with indexes.
-- Migration to partitioned tables can be done via pg_partman or manual DDL.
--
-- Tables to partition when volume demands:
--   messages              → by (conversation_id range hash) or (created_at range)
--   message_parts         → by (created_at range), co-located with messages
--   request_records       → by (created_at range)
--   request_steps         → by (created_at range)
--   agent_runs            → by (created_at range)
--   llm_transactions      → by (created_at range)
--   tool_calls            → by (created_at range)
--   billing_ledger        → by (created_at range)
--   audit_events          → by (created_at range)
--   notifications         → by (created_at range)
--   alert_events          → by (triggered_at range)
--
-- Example migration (when ready):
--
-- CREATE TABLE messages_partitioned (LIKE messages INCLUDING ALL)
--     PARTITION BY RANGE (created_at);
-- CREATE TABLE messages_y2025m01 PARTITION OF messages_partitioned
--     FOR VALUES FROM ('2025-01-01') TO ('2025-02-01');
-- ...


-- ============================================================================
-- 20. FULL-TEXT SEARCH SUPPORT
-- ============================================================================

-- GIN index on message text for search across conversations.
-- At scale, consider dedicated search engine (Elasticsearch / Meilisearch).

CREATE INDEX idx_messages_fts ON messages USING GIN(
    to_tsvector('english', COALESCE(text_preview, ''))
);

-- Conversation title/summary search
CREATE INDEX idx_conversations_fts ON conversations USING GIN(
    to_tsvector('english', COALESCE(title, '') || ' ' || COALESCE(summary, ''))
);

-- Agent name/description search
CREATE INDEX idx_agents_fts ON agents USING GIN(
    to_tsvector('english', COALESCE(name, '') || ' ' || COALESCE(description, ''))
);


-- ============================================================================
-- 21. HELPER VIEWS
-- ============================================================================

-- Active agent runs (for monitoring / concurrency control)
CREATE VIEW v_active_agent_runs AS
SELECT
    ar.id,
    ar.agent_id,
    ar.workspace_id,
    ar.status,
    ar.trigger_type,
    ar.depth,
    ar.queued_at,
    ar.started_at,
    a.name AS agent_name,
    a.role AS agent_role,
    a.parent_agent_id
FROM agent_runs ar
JOIN agents a ON a.id = ar.agent_id
WHERE ar.status IN ('queued', 'running', 'awaiting_tool', 'awaiting_approval');

-- Workspace usage summary (for quotas / billing dashboard)
CREATE VIEW v_workspace_usage_daily AS
SELECT
    lt.workspace_id,
    DATE(lt.created_at) AS day,
    COUNT(*)            AS llm_call_count,
    SUM(lt.tokens_in)   AS total_tokens_in,
    SUM(lt.tokens_out)  AS total_tokens_out,
    SUM(lt.cost_usd)    AS total_cost_usd,
    COUNT(DISTINCT lt.user_id) AS active_users
FROM llm_transactions lt
WHERE lt.created_at >= CURRENT_DATE - INTERVAL '30 days'
GROUP BY lt.workspace_id, DATE(lt.created_at);

-- Conversation hydration view (for fast chat load)
CREATE VIEW v_conversation_hydration AS
SELECT
    c.id AS conversation_id,
    c.workspace_id,
    c.type,
    c.title,
    c.status,
    c.last_message_at,
    c.message_count,
    c.tags,
    (
        SELECT json_agg(json_build_object(
            'id', cp.id,
            'type', cp.participant_type,
            'user_id', cp.user_id,
            'agent_id', cp.agent_id,
            'role', cp.role
        ))
        FROM chat_participants cp
        WHERE cp.conversation_id = c.id AND cp.left_at IS NULL
    ) AS participants
FROM conversations c
WHERE c.status = 'active';


-- ============================================================================
-- 22. CONVERSATION TYPE EXTENSIONS
-- ============================================================================

-- Extended conversation types from the requirement doc:
-- The conversation_type ENUM covers: agent_chat, human_chat, mixed, system.
-- For finer granularity (asset_chat, research_chat, execution_thread, alert_thread, etc.)
-- we use a dedicated field instead of bloating the ENUM.

ALTER TABLE conversations ADD COLUMN IF NOT EXISTS subtype TEXT;
-- Values: 'direct', 'asset', 'research', 'shared', 'group', 'execution', 'alert', 'digest'

ALTER TABLE conversations ADD COLUMN IF NOT EXISTS default_asset TEXT;
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS default_provider TEXT;
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS default_model TEXT;
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS title_source TEXT DEFAULT 'auto';
-- Values: 'manual', 'auto', 'system', 'agent'

CREATE INDEX idx_conversations_subtype  ON conversations(subtype) WHERE subtype IS NOT NULL;
CREATE INDEX idx_conversations_asset    ON conversations(default_asset) WHERE default_asset IS NOT NULL;


-- ============================================================================
-- 23. MESSAGE LIFECYCLE SUPPORT
-- ============================================================================

-- Extended message statuses for streaming lifecycle.
-- The messages.status TEXT field supports: 'visible', 'deleted', 'redacted'
-- For streaming lifecycle, add:

ALTER TABLE messages ADD COLUMN IF NOT EXISTS stream_status TEXT DEFAULT 'complete';
-- Values: 'created', 'streaming', 'complete', 'error', 'cancelled', 'partial'

ALTER TABLE messages
    ADD CONSTRAINT chk_messages_stream_status
    CHECK (stream_status IN ('created', 'streaming', 'complete', 'error', 'cancelled', 'partial'));

ALTER TABLE messages ADD COLUMN IF NOT EXISTS branch_id UUID;
-- For branching: messages in same conversation can be in different branches.
-- NULL = main branch. Non-null = alternative branch root.

CREATE INDEX idx_messages_branch        ON messages(conversation_id, branch_id)
                                        WHERE branch_id IS NOT NULL;


-- ============================================================================
-- 24. COMPLETE TABLE DEPENDENCY ORDER (for clean deploy)
-- ============================================================================

-- Deploy order (respects FK dependencies):
--
--  1.  extensions & enums
--  2.  users
--  3.  workspaces
--  4.  workspace_members
--  5.  user_linked_accounts
--  6.  conversations
--  7.  chat_participants          (deferred FK to agents)
--  8.  messages                   (deferred FK to requests, agents)
--  9.  message_parts
-- 10.  requests                   (+ ALTER messages FK)
-- 11.  request_steps              (deferred FK to agent_runs)
-- 12.  request_records
-- 13.  widgets
-- 14.  attachments
-- 15.  agents                     (+ ALTER chat_participants, messages, requests FKs)
-- 16.  agent_versions             (+ ALTER agents.active_version_id FK)
-- 17.  agent_runs                 (+ ALTER request_steps FK)
-- 18.  agent_memory_snapshots
-- 19.  agent_score_snapshots
-- 20.  agent_marketplace_profiles
-- 21.  agent_forks
-- 22.  agent_installs
-- 23.  tool_calls
-- 24.  llm_transactions
-- 25.  billing_ledger
-- 26.  alert_rules
-- 27.  alert_events
-- 28.  wallet_bindings
-- 29.  execution_intents
-- 30.  execution_actions
-- 31.  portfolio_snapshot_refs
-- 32.  schedules
-- 33.  notifications
-- 34.  integrations
-- 35.  tags
-- 36.  topics
-- 37.  entity_tags
-- 38.  entity_topics
-- 39.  audio_assets
-- 40.  audit_events
-- 41.  agent_rewards
-- 42.  agent_rankings
-- 43.  FTS indexes
-- 44.  views
-- 45.  ALTER extensions (subtype, stream_status, etc.)
--
-- Total: 41 tables, 3 views, ~87 indexes

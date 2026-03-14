# Backend v2 Development Plan (Epics, Phases, Detailed Tasks)

Date: 2026-03-13
Scope: backend, persistence, APIs, runtime reliability, multi-tenant security
Primary target: production-ready chat control plane on PostgreSQL with Alembic

References:
- `docs/research/database-schema-final v2.md`
- `docs/research/database-schema-v2-alembic-packaging.md`
- `docs/SPRINT_1_BACKEND_TASK_LIST.md`
- `docs/DATA_CONTRACTS_AVRO_PLAN.md`
- `docs/architecture.md`

## Product and architecture goals

- Goal G1: chat must be fully persistent and recoverable across refresh/reconnect/restart.
- Goal G2: request lifecycle must be auditable (`request`, `steps`, `records`, later `tool/llm/billing`).
- Goal G3: multi-tenant isolation must be enforceable first by app logic, then by RLS.
- Goal G4: schema growth must be phased to avoid big-bang risk.
- Goal G5: every phase must ship with tests, observability, and rollback strategy.
- Goal G6: analytics events must be Avro-contract-based for Spark/Iceberg compatibility.

## Non-negotiable principles

- UUID-first identity model (`users.id` canonical, `external_id` from auth `sub`).
- Workspace-first data ownership (`workspace_id` on tenant-scoped tables).
- Idempotent write paths for request and billing-sensitive records.
- Append-only records for audit and financial traces.
- Migration-first development: DB revision exists before service code relies on it.
- Event-contract-first analytics: Kafka payloads must validate against versioned Avro schemas.

## Phase map (high level)

- Phase 1 (Sprint 1): chat persistence foundation (P0)
- Phase 2 (Sprint 2): observability and economic traceability (P1)
- Phase 3 (Sprint 3): hardening and tenant isolation (P1)
- Phase 4 (Sprint 4): agent runtime and marketplace foundation (P2)
- Phase 5 (Sprint 5): alerts, wallet, execution flows (P2)
- Phase 6 (Sprint 6): notifications, integrations, taxonomy, audio, ranking (P2)
- Phase 7 (Sprint 7): Avro governance and lakehouse standardization (P1)

## Current progress snapshot

- Phase 1: in progress.
- Completed:
  - Alembic foundation and revisions `001..005`.
  - Greenfield identity bootstrap (`users/workspaces/workspace_members/user_linked_accounts`).
  - Write path persistence for user/assistant messages, request state, and request records.
  - Legacy `chat_history` dual-write made optional behind feature flag (default OFF).
  - Assistant message lifecycle persistence (`created` -> `streaming` -> `complete|error`).
  - Reconnect API endpoint `GET /api/messages/{conversation_id}`.
  - Initial Avro v1 contracts bootstrapped under `schemas/avro/`.
  - Avro publisher abstraction added with env-based backend/topic mapping.
  - Avro emit hooks wired from message/request/record/llm persistence paths.
  - Schema Registry compatibility check script and Spark/Iceberg ingestion templates added.
  - Kafka/Registry auth-TLS knobs, retry policy, and DLQ publishing added.
  - Spark template upgraded to Confluent Avro decode by schema-id.
  - Spark late-arrival + watermark dedupe policy added; late events isolated in dedicated Iceberg table.
  - DLQ replay script added for operational recovery.
  - Streaming counters added (`/metrics`) for publish failures/retries/DLQ volume.
  - Spark decode failures now emitted as Prometheus-style counter logs.
  - PromQL alert pack documented for backend streaming SLO/incident detection.
  - Freshness/lag dashboard query pack added for topic-level SLO monitoring.
  - End-to-end streaming release-readiness checklist added.
  - Linked-account idempotency/ownership test coverage added.
- In progress:
  - Sprint-1 stabilization (`S1-E6`): reconnect loop hardening, FK ordering fixes, hydration replay cleanup.
  - Chat protocol unification (`S1-E7`): one event standard for messages/widgets/process logs/request records.
  - Cursor and page-size tuning for high-volume message history endpoints.
  - Integration test coverage for linked-account ownership constraints and DB-backed reconnect.

Runtime findings from manual UAT + logs:
- DB persistence for user/assistant messages is working (rows present in `messages`).
- Primary user-visible defect is protocol divergence at replay/render time:
  - mixed hydration/live tails,
  - oversized `request_record` replay on reconnect,
  - cross-asset late-widget tails (`Asset mismatch`) during chat switch.
- Current remediation direction is protocol-first (`chat_id` mandatory for all artifacts) and DB-first hydrate by chat timeline.

---

## Table rollout by phase

## Phase 1 table set (created)

- `users`
- `workspaces`
- `workspace_members`
- `user_linked_accounts`
- `conversations`
- `chat_participants`
- `messages`
- `message_parts`
- `requests`
- `request_steps`
- `request_records`
- `widgets`
- `attachments`

Alembic revisions: `001..005`

## Phase 2 table set (created)

- `tool_calls`
- `llm_transactions`
- `billing_ledger`

Alembic revisions: `008` (+ relevant indexes/constraints from `013/014` for these tables)

## Phase 3 hardening objects (created)

- Deferred FKs and denormalized conversation FKs
- Scoped idempotency unique indexes
- Status/type consistency CHECK constraints
- `set_updated_at()` and update triggers
- `forbid_update_delete()` and append-only triggers
- RLS policies for workspace isolation

Alembic revisions: `012`, `013`, `014`, `015`, `016`

## Phase 4 table set (created)

- `agents`
- `agent_versions`
- `agent_runs`
- `agent_memory_snapshots`
- `agent_score_snapshots`
- `agent_marketplace_profiles`
- `agent_forks`
- `agent_installs`

Alembic revisions: `006`, `007`

## Phase 5 table set (created)

- `alert_rules`
- `alert_events`
- `wallet_bindings`
- `execution_intents`
- `execution_actions`
- `portfolio_snapshot_refs`

Alembic revisions: `009`

## Phase 6 table set (created)

- `schedules`
- `notifications`
- `integrations`
- `tags`
- `topics`
- `entity_tags`
- `entity_topics`
- `audio_assets`
- `audit_events`
- `agent_rewards`
- `agent_rankings`

Alembic revisions: `010`, `011`, `017` (views/FTS/extensions)

---

## Detailed epics and tasks by phase

## Phase 1 - Chat Persistence Foundation (P0)

## Epic P1-E1: Alembic and schema bootstrap

- [ ] Create revisions `001..005` with clean upgrade/downgrade.
- [ ] Add migration CI step using disposable PostgreSQL.
- [ ] Validate indexes for message and request read paths.
- [ ] Validate CHECK constraints around participants and message sender consistency.

## Epic P1-E2: Identity and tenant bootstrap

- [ ] Implement user bootstrap by `external_id` from auth claims.
- [ ] Implement username policy on bootstrap:
  - `preferred_username`/`nickname` from claims,
  - fallback slug from `display_name`,
  - fallback `user_<8-char-id>`,
  - collision retries with suffixes.
- [ ] Implement personal workspace bootstrap and owner membership.
- [ ] Implement user linked account model for `telegram` and `x`.
- [ ] Upsert linked account from auth claims/webhook auth data when present.
- [ ] Persist UUID `user_id` and `workspace_id` in request/session context.
- [ ] Add idempotent connect behavior for repeated connects.

## Epic P1-E3: Chat write model

- [ ] Persist user messages into `messages` + `message_parts`.
- [ ] Persist assistant/system/tool messages in same model.
- [ ] Persist request lifecycle into `requests/request_steps/request_records`.
- [ ] Persist widget metadata into `widgets` when widget events are emitted.
- [ ] Keep conversation denormalized counters updated atomically.

## Epic P1-E4: Chat read model and hydration

- [ ] Implement thread list API from `conversations`.
- [ ] Implement conversation lookup API by `chat_id`.
- [ ] Implement cursor-based message history API with parts.
- [ ] Hydration reads persisted DB history first, runtime cache second.
- [ ] Ensure request records replay in strict order.
- [ ] Replace mixed replay with DB-first snapshot + live tail by `chat_id` and monotonic `seq`.

## Epic P1-E5: P0 quality gates

- [ ] Integration tests for persist/reconnect/reload.
- [ ] Negative tests for unauthorized workspace access.
- [ ] Metrics and logs for DB read/write failures.
- [ ] Runbook for DB degraded mode.
- [ ] Browser E2E for refresh/switch correctness without cookie reset.

## Epic P1-E6: Stabilization extension (post-UAT)

- [x] Enforce request-row bootstrap before FK-dependent message/request_record writes.
- [x] Add reconnect and persistence integration tests for cross-workspace and hydration paths.
- [~] Reduce hydration replay noise and deduplicate widget/request_record replay payloads.
- [~] Eliminate `Asset mismatch` tails by strict chat-bound live event isolation.
- [~] Close reconnect loops causing user-visible perpetual `Connecting...` states.

## Epic P1-E7: Unified Chat Protocol (single standard for all artifacts)

- [ ] Define `ChatEventV1` envelope for all artifacts (`user_message`, `assistant_message`, `widget`, `process_event`, `request_record`, `system_state`).
- [ ] Require `chat_id` + `event_id` + `source` for every emitted event.
- [ ] Unify backend emit path (`emit_event`) and remove ad-hoc artifact branches.
- [ ] Build one frontend reducer keyed by (`chat_id`, `seq`, `event_id`) with idempotent apply.
- [ ] Implement DB snapshot + live tail protocol for reconnect/switch.
- [ ] Validate with 30-cycle browser stress suite (refresh/switch/active request handoff).

Exit criteria:
- Chat is durable and replayable.
- No dependency on ephemeral-only storage for historical chat.
- One protocol governs all artifacts; no separate widget/text/process replay semantics.

## Phase 2 - Processing and Billing Traceability (P1)

## Epic P2-E1: Tool and LLM persistence

- [ ] Create `008` migration and wire runtime writes.
- [ ] Persist one `llm_transactions` row per LLM call.
- [ ] Persist one `tool_calls` row per tool invocation.
- [ ] Link rows to `request_id`, `step_id`, `conversation_id`, `workspace_id`.

## Epic P2-E2: Billing ledger integration

- [ ] Persist billing events into `billing_ledger` for all charge/refund paths.
- [ ] Use scoped idempotency keys `(workspace_id, idempotency_key)`.
- [ ] Expose ledger query endpoints for internal admin/debug.

## Epic P2-E3: Cost attribution API

- [ ] Add endpoint to return request-level cost breakdown.
- [ ] Add endpoint to return daily workspace usage summary.
- [ ] Validate consistency: request totals match underlying llm/tool/billing sums.

## Epic P2-E4: Reliability and reconciliation

- [ ] Add reconciliation job: compare runtime events with persisted traces.
- [ ] Add drift alerts when billing and LLM/tool totals mismatch.
- [ ] Add retry-safe writes for transient DB/network failures.

## Epic P2-E5: Avro producer bootstrap

- [x] Publish `chat.message.created.v1` events from message persistence hooks.
- [x] Publish `chat.request.state_changed.v1` events from request state emitter.
- [x] Publish `chat.request.recorded.v1` events from request-record path.
- [x] Publish `chat.llm.transaction.v1` events from LLM provider usage path.
- [x] Validate payloads against Avro schema before broker publish.

Exit criteria:
- Every request has a traceable technical and financial footprint.

## Phase 3 - Hardening, Security, and Operational Safety (P1)

## Epic P3-E1: Deferred FK completion and semantic constraints

- [ ] Apply `012` for deferred FKs.
- [ ] Apply `014` for status/type/purpose consistency checks.
- [ ] Add validation tests for each constraint domain.

## Epic P3-E2: Hot-path indexes

- [ ] Apply `013` indexes in production-safe windows.
- [ ] Benchmark pre/post index read latency.
- [ ] Remove redundant indexes if planner shows no benefit.

## Epic P3-E3: Operational triggers

- [ ] Apply `015` `updated_at` triggers for mutable tables.
- [ ] Apply append-only triggers for audit/ledger/llm/request_records/execution_actions.
- [ ] Add explicit admin runbook for approved correction workflow (compensating records, not updates).

## Epic P3-E4: Workspace RLS

- [ ] Apply `016` RLS policies.
- [ ] Ensure every DB session sets `app.current_workspace_id`.
- [ ] Add cross-workspace deny tests for REST and Socket paths.
- [ ] Add service/admin role strategy for controlled bypass.

Exit criteria:
- Tenant boundaries are DB-enforced.
- Immutable records cannot be silently modified.

## Phase 4 - Agent Runtime and Marketplace Foundation (P2)

## Epic P4-E1: Agent core data model

- [ ] Create `006` migrations and repositories for `agents/agent_versions`.
- [ ] Implement create/update/publish lifecycle for agent versions.
- [ ] Wire `requests.primary_agent_id` and sender agent fields where applicable.

## Epic P4-E2: Agent execution model

- [ ] Create `007` runtime tables (`agent_runs`, memory snapshots).
- [ ] Persist delegation tree (`parent_run_id`, `depth`) and guard recursion.
- [ ] Link request steps to agent runs.

## Epic P4-E3: Marketplace metadata

- [ ] Persist profile, forks, installs.
- [ ] Add internal read APIs for listings and install counts.
- [ ] Add anti-duplication constraints and install idempotency.

Exit criteria:
- Agent runs are persistent, queryable, and attributable.

## Phase 5 - Alerts and Execution Domain (P2)

## Epic P5-E1: Alerting persistence

- [ ] Create `alert_rules` and `alert_events` via `009`.
- [ ] Persist alert triggers and sent channels.
- [ ] Add API for listing active rules and recent triggers.

## Epic P5-E2: Wallet binding and policy controls

- [ ] Persist wallet bindings with risk policies and kill-switch fields.
- [ ] Validate status transitions and uniqueness on chain/address per workspace.
- [ ] Add secure mutation endpoints with audit hooks.

## Epic P5-E3: Execution lifecycle

- [ ] Persist execution intents (draft -> approval -> execution).
- [ ] Persist execution actions (submitted/confirmed/failed/reverted).
- [ ] Add execution timeline API for a conversation/request.

## Epic P5-E4: Portfolio snapshot references

- [ ] Persist serving/lakehouse snapshot references for portfolio state.
- [ ] Add API for latest snapshot per wallet/user.

Exit criteria:
- Intent-to-execution lifecycle is durable and auditable.

## Phase 6 - Platform Breadth and Productization (P2)

## Epic P6-E1: Notifications and schedules

- [ ] Create `schedules` and `notifications` models and APIs.
- [ ] Persist and deliver notification lifecycle (`pending` -> `sent` -> `read`).
- [ ] Add scheduler integration for recurring tasks.

## Epic P6-E2: External integrations

- [ ] Create `integrations` table and credential reference model.
- [ ] Add install/revoke/status APIs.
- [ ] Add audit events on all integration mutations.

## Epic P6-E3: Taxonomy and knowledge links

- [ ] Create `tags/topics/entity_tags/entity_topics` and APIs.
- [ ] Add tagging workflows for conversations, agents, and artifacts.

## Epic P6-E4: Audio and multimodal persistence

- [ ] Create `audio_assets` storage metadata path.
- [ ] Persist STT/TTS statuses and references.
- [ ] Add retrieval API for message-linked audio assets.

## Epic P6-E5: Rewards and rankings

- [ ] Persist `agent_rewards` and settlement lifecycle.
- [ ] Persist `agent_rankings` snapshots.
- [ ] Add read APIs for leaderboard and payout history.

## Epic P6-E6: Search and views

- [ ] Apply `017` FTS indexes and helper views.
- [ ] Add query APIs that leverage `v_conversation_hydration` and usage views.

Exit criteria:
- Full product breadth is supported by durable, queryable backend storage.

## Phase 7 - Avro Contracts and Lakehouse Standardization (P1)

## Epic P7-E1: Schema Registry governance

- [ ] Configure subject naming and `BACKWARD` compatibility mode.
- [x] Add CI compatibility checks for changed `.avsc` schemas.
- [x] Add release workflow to register new schema versions safely.

## Epic P7-E2: Spark ingestion standardization

- [x] Decode Avro payloads from Kafka by schema-id in Spark jobs.
- [x] Map decoded events into curated Iceberg tables.
- [x] Add late-arrival handling and watermark policy per topic.

## Epic P7-E3: Data quality and replay operations

- [x] Add alerts for schema decode failures and contract drift.
- [x] Add freshness/lag SLO dashboards per analytics topic.
- [x] Add replay runbook for failed windows/partitions.

Exit criteria:
- Spark and Iceberg ingestion uses only registered Avro contracts.

---

## Cross-phase engineering tracks (run continuously)

## Track X1: Testing strategy

- [ ] Unit tests for repositories and service adapters.
- [ ] Integration tests per phase for API + persistence behavior.
- [ ] Migration tests on empty DB and on non-empty DB snapshots.
- [ ] Concurrency tests for duplicate request and idempotency behavior.

## Track X2: Performance and scaling

- [ ] Track p50/p95 for message write and history read.
- [ ] Track DB pool saturation and lock wait metrics.
- [ ] Introduce partitioning when table thresholds are reached (per section 19 in schema doc).

## Track X3: Observability and operations

- [ ] Correlate logs with `trace_id`, `request_id`, `conversation_id`, `workspace_id`.
- [ ] Define SLOs for chat availability and history retrieval.
- [ ] Add incident playbooks for DB outage, migration rollback, RLS misconfiguration.

## Track X4: API and contract governance

- [ ] Keep `docs/API.md` versioned with each phase.
- [ ] Introduce response schema snapshots and contract tests.
- [ ] Add deprecation policy for legacy endpoints.

## Track X5: Data contract governance (Avro)

- [ ] Keep `schemas/avro/` as single source of analytics event contracts.
- [ ] Enforce schema compatibility checks in CI.
- [ ] Require consumer-impact note for each contract change.

## Track X6: Data lifecycle and compliance

- [ ] Define retention policy per domain table.
- [ ] Implement data export and deletion workflow for workspace-level requests.
- [ ] Ensure audit immutability and compensating-event correction process.

---

## Milestone-level acceptance criteria

## Milestone M1 (end of Phase 1)

- User can open chat, send messages, refresh, and see full persisted history.
- Request records survive reconnect and service restart.

## Milestone M2 (end of Phase 3)

- Processing + cost telemetry is complete and reconciled.
- Workspace isolation is enforced at DB policy level.

## Milestone M3 (end of Phase 6)

- Full product backend domains are persisted and queryable.
- Operational runbooks and SLO dashboards cover all critical flows.

---

## Immediate execution guidance

- Use `docs/SPRINT_1_BACKEND_TASK_LIST.md` as the active execution board now.
- Do not start Phase 2 before Phase 1 exit criteria are green in staging.
- Keep migration PRs small: one revision (or tightly related pair) per PR.

# Database Schema v2 -> Alembic Packaging

Date: 2026-03-13
Source spec: `docs/research/database-schema-final v2.md`
Target: PostgreSQL 16+, SQLAlchemy/Alembic

Note: Kafka/Spark/Iceberg event contracts are managed separately in Avro files:
`schemas/avro/*.avsc` and `docs/DATA_CONTRACTS_AVRO_PLAN.md`.

## Packaging goals

- Keep deploys safe and reversible (except explicit append-only policy layer).
- Separate schema creation from strict hardening (checks, triggers, RLS).
- Keep identity bootstrap simple for greenfield users via `users.external_id` from auth claims.

## Revision chain

Use linear revisions first (no branching), then split by concern.

1. `001_core_enums_extensions`
2. `002_identity_workspace`
3. `003_conversation_message_core`
4. `004_requests_processing`
5. `005_widgets_attachments`
6. `006_agents_core`
7. `007_agents_runtime_marketplace`
8. `008_tooling_llm_billing`
9. `009_alert_wallet_execution`
10. `010_schedule_notification_integration`
11. `011_taxonomy_audio_audit_rewards`
12. `012_deferred_foreign_keys`
13. `013_indexes_hot_path`
14. `014_constraints_semantic_checks`
15. `015_operational_triggers_append_only`
16. `016_rls_workspace_isolation`
17. `017_views_fts_extensions`

## Revision contents

### `001_core_enums_extensions`
- `CREATE EXTENSION`: `pgcrypto`, `pg_trgm`.
- All enum types from section `0`.

### `002_identity_workspace`
- Tables: `users`, `workspaces`, `workspace_members`, `user_linked_accounts`.
- Indexes on workspace memberships.
- Bootstrap note: `users.external_id` is populated directly from auth `sub` on first connect.
- Linked account note: optional social bindings (`telegram`, `x`) persist in `user_linked_accounts`.

### `003_conversation_message_core`
- Tables: `conversations`, `chat_participants`, `messages`, `message_parts`.
- Core indexes for conversation/message read path.
- Do not add deferred FKs yet (`agent_id`, `request_id`, `tool_call_id`, `widget_id`, `attachment_id`).

### `004_requests_processing`
- Tables: `requests`, `request_steps`, `request_records`.
- `ALTER TABLE messages` -> FK to `requests`.

### `005_widgets_attachments`
- Tables: `widgets`, `attachments`.

### `006_agents_core`
- Tables: `agents`, `agent_versions`.
- `ALTER TABLE agents` -> FK `active_version_id`.
- `ALTER TABLE chat_participants/messages/requests` -> agent-related FKs.

### `007_agents_runtime_marketplace`
- Tables: `agent_runs`, `agent_memory_snapshots`, `agent_score_snapshots`, `agent_marketplace_profiles`, `agent_forks`, `agent_installs`.
- `ALTER TABLE request_steps` -> FK `agent_run_id`.

### `008_tooling_llm_billing`
- Tables: `tool_calls`, `llm_transactions`, `billing_ledger`.

### `009_alert_wallet_execution`
- Tables: `alert_rules`, `alert_events`, `wallet_bindings`, `execution_intents`, `execution_actions`, `portfolio_snapshot_refs`.

### `010_schedule_notification_integration`
- Tables: `schedules`, `notifications`, `integrations`.

### `011_taxonomy_audio_audit_rewards`
- Tables: `tags`, `topics`, `entity_tags`, `entity_topics`, `audio_assets`, `audit_events`, `agent_rewards`, `agent_rankings`.

### `012_deferred_foreign_keys`
- Add remaining FKs that were intentionally deferred:
  - `message_parts.tool_call_id -> tool_calls.id`
  - `message_parts.widget_id -> widgets.id`
  - `message_parts.attachment_id -> attachments.id`
  - conversation FKs for denormalized columns in `request_steps/request_records/tool_calls/llm_transactions`.

### `013_indexes_hot_path`
- Add non-blocking read/write path indexes (CONCURRENTLY in production windows):
  - sender/agent, request conversation timeline, message_parts refs, llm transactions by conversation, notifications by workspace.
- Add scoped idempotency unique indexes.

### `014_constraints_semantic_checks`
- Add CHECK constraints for status/purpose/type fields.
- Add participant and sender consistency checks.
- Add stream lifecycle check for `messages.stream_status`.

### `015_operational_triggers_append_only`
- `set_updated_at()` function + update triggers for mutable tables.
- `forbid_update_delete()` function + append-only triggers for immutable ledgers/logs.

### `016_rls_workspace_isolation`
- `ENABLE ROW LEVEL SECURITY`.
- Workspace policies using `current_setting('app.current_workspace_id', true)::uuid`.
- Include conversation-derived policies for tables without direct `workspace_id` (`messages`, `message_parts`, `chat_participants`).

### `017_views_fts_extensions`
- FTS indexes.
- Helper views.
- Optional post-core ALTERs (`conversations.subtype`, defaults, `messages.stream_status`, `messages.branch_id`).

## Deployment profile

- Stage A (must-have before app cutover): `001`..`014`.
- Stage B (after integration tests): `015`.
- Stage C (after app passes workspace-context contract): `016`.
- Stage D (read optimization and convenience): `017`.

## Rollback strategy

- Revisions `001`..`014`: standard Alembic downgrade.
- `015`: keep as separate deploy window; rollback = drop triggers/functions only.
- `016`: rollback = disable RLS policies/tables first, then drop policies.
- Never rollback by dropping live data tables in production; use forward-fix migrations.

## App contract required for `016`

- Every DB session must set workspace context:

```sql
SET app.current_workspace_id = '<workspace-uuid>';
```

- Background jobs must set explicit workspace per unit of work.
- Admin/service role must be explicitly granted bypass behavior (do not rely on default superuser path).

## Preflight checklist (before first prod deploy)

- Alembic env points to PostgreSQL 16+.
- SQLAlchemy models use UUID consistently (no legacy TEXT FK paths).
- Identity bootstrap path creates `users/workspaces/workspace_members` for first-time users.
- Identity bootstrap guarantees unique non-empty `users.username`.
- If claims include social bindings, bootstrap/upsert `user_linked_accounts` for `telegram`/`x`.
- Integration tests cover: create chat -> message -> request -> tool/llm logs -> billing -> notification.
- RLS tests cover cross-workspace deny and same-workspace allow.

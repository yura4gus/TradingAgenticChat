"""Create requests and processing tables

Revision ID: 004_requests_processing
Revises: 003_conversation_message_core
Create Date: 2026-03-13
"""

from __future__ import annotations

from alembic import op

revision = "004_requests_processing"
down_revision = "003_conversation_message_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE requests (
            id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            conversation_id     UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            user_id             UUID NOT NULL REFERENCES users(id),
            primary_agent_id    UUID,
            kind                TEXT NOT NULL,
            status              request_status NOT NULL DEFAULT 'pending',
            context_refs        JSONB DEFAULT '{}',
            input_summary       TEXT,
            error_code          TEXT,
            error_message       TEXT,
            tokens_in           INT NOT NULL DEFAULT 0,
            tokens_out          INT NOT NULL DEFAULT 0,
            cost_usd            NUMERIC(12,6) NOT NULL DEFAULT 0,
            started_at          TIMESTAMPTZ,
            completed_at        TIMESTAMPTZ,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_requests_conv ON requests(conversation_id, created_at DESC)")
    op.execute("CREATE INDEX idx_requests_user ON requests(user_id, created_at DESC)")
    op.execute("CREATE INDEX idx_requests_ws ON requests(workspace_id, created_at DESC)")
    op.execute(
        """
        CREATE INDEX idx_requests_status
        ON requests(status)
        WHERE status NOT IN ('completed', 'failed', 'cancelled')
        """
    )
    op.execute(
        """
        CREATE INDEX idx_requests_primary_agent
        ON requests(primary_agent_id)
        WHERE primary_agent_id IS NOT NULL
        """
    )

    op.execute(
        """
        CREATE TABLE request_steps (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            request_id      UUID NOT NULL REFERENCES requests(id) ON DELETE CASCADE,
            conversation_id UUID NOT NULL,
            ordinal         INT NOT NULL,
            type            request_step_type NOT NULL,
            status          request_step_status NOT NULL DEFAULT 'pending',
            stage           TEXT,
            label           TEXT,
            agent_id        UUID,
            agent_run_id    UUID,
            started_at      TIMESTAMPTZ,
            completed_at    TIMESTAMPTZ,
            duration_ms     INT,
            tokens_in       INT NOT NULL DEFAULT 0,
            tokens_out      INT NOT NULL DEFAULT 0,
            cost_usd        NUMERIC(12,6) NOT NULL DEFAULT 0,
            input           JSONB DEFAULT '{}',
            output          JSONB DEFAULT '{}',
            metadata        JSONB DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (request_id, ordinal)
        )
        """
    )
    op.execute("CREATE INDEX idx_request_steps_req ON request_steps(request_id, ordinal)")
    op.execute(
        "CREATE INDEX idx_request_steps_agent ON request_steps(agent_id) WHERE agent_id IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX idx_request_steps_conv ON request_steps(conversation_id, created_at DESC)"
    )

    op.execute(
        """
        CREATE TABLE request_records (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            request_id      UUID NOT NULL REFERENCES requests(id) ON DELETE CASCADE,
            workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            conversation_id UUID NOT NULL,
            ordinal         INT NOT NULL,
            record_type     TEXT NOT NULL,
            body            TEXT,
            payload         JSONB DEFAULT '{}',
            payload_ref     TEXT,
            idempotency_key TEXT,
            metadata        JSONB DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (request_id, ordinal)
        )
        """
    )
    op.execute("CREATE INDEX idx_request_records_req ON request_records(request_id, ordinal)")
    op.execute(
        "CREATE INDEX idx_request_records_conv ON request_records(conversation_id, created_at)"
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_request_records_ws_idempotency
        ON request_records(workspace_id, idempotency_key)
        WHERE idempotency_key IS NOT NULL AND idempotency_key <> ''
        """
    )

    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT fk_messages_request
        FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE SET NULL
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE messages DROP CONSTRAINT IF EXISTS fk_messages_request")

    op.execute("DROP INDEX IF EXISTS uq_request_records_ws_idempotency")
    op.execute("DROP INDEX IF EXISTS idx_request_records_conv")
    op.execute("DROP INDEX IF EXISTS idx_request_records_req")
    op.execute("DROP TABLE IF EXISTS request_records")

    op.execute("DROP INDEX IF EXISTS idx_request_steps_conv")
    op.execute("DROP INDEX IF EXISTS idx_request_steps_agent")
    op.execute("DROP INDEX IF EXISTS idx_request_steps_req")
    op.execute("DROP TABLE IF EXISTS request_steps")

    op.execute("DROP INDEX IF EXISTS idx_requests_primary_agent")
    op.execute("DROP INDEX IF EXISTS idx_requests_status")
    op.execute("DROP INDEX IF EXISTS idx_requests_ws")
    op.execute("DROP INDEX IF EXISTS idx_requests_user")
    op.execute("DROP INDEX IF EXISTS idx_requests_conv")
    op.execute("DROP TABLE IF EXISTS requests")

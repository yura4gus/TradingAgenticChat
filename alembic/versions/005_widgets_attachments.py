"""Create widgets and attachments tables

Revision ID: 005_widgets_attachments
Revises: 004_requests_processing
Create Date: 2026-03-13
"""

from __future__ import annotations

from alembic import op

revision = "005_widgets_attachments"
down_revision = "004_requests_processing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE widgets (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            request_id      UUID REFERENCES requests(id) ON DELETE SET NULL,
            message_id      UUID REFERENCES messages(id) ON DELETE SET NULL,
            type            widget_type NOT NULL,
            title           TEXT,
            data            JSONB DEFAULT '{}',
            payload_ref     TEXT,
            template_version TEXT,
            expired         BOOLEAN NOT NULL DEFAULT false,
            expires_at      TIMESTAMPTZ,
            metadata        JSONB DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_widgets_conv ON widgets(conversation_id, created_at DESC)")
    op.execute("CREATE INDEX idx_widgets_request ON widgets(request_id)")
    op.execute("CREATE INDEX idx_widgets_type ON widgets(type)")

    op.execute(
        """
        CREATE TABLE attachments (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            conversation_id UUID REFERENCES conversations(id) ON DELETE SET NULL,
            message_id      UUID REFERENCES messages(id) ON DELETE SET NULL,
            owner_user_id   UUID REFERENCES users(id) ON DELETE SET NULL,
            filename        TEXT,
            mime_type       TEXT,
            size_bytes      BIGINT,
            storage_key     TEXT NOT NULL,
            checksum        TEXT,
            purpose         TEXT,
            metadata        JSONB DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_attachments_conv ON attachments(conversation_id)")
    op.execute("CREATE INDEX idx_attachments_ws ON attachments(workspace_id)")
    op.execute("CREATE INDEX idx_attachments_msg ON attachments(message_id)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_attachments_msg")
    op.execute("DROP INDEX IF EXISTS idx_attachments_ws")
    op.execute("DROP INDEX IF EXISTS idx_attachments_conv")
    op.execute("DROP TABLE IF EXISTS attachments")

    op.execute("DROP INDEX IF EXISTS idx_widgets_type")
    op.execute("DROP INDEX IF EXISTS idx_widgets_request")
    op.execute("DROP INDEX IF EXISTS idx_widgets_conv")
    op.execute("DROP TABLE IF EXISTS widgets")

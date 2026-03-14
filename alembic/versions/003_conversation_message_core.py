"""Create conversation and message core tables

Revision ID: 003_conversation_message_core
Revises: 002_identity_workspace
Create Date: 2026-03-13
"""

from __future__ import annotations

from alembic import op

revision = "003_conversation_message_core"
down_revision = "002_identity_workspace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE conversations (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            created_by      UUID NOT NULL REFERENCES users(id),
            type            conversation_type NOT NULL DEFAULT 'agent_chat',
            status          conversation_status NOT NULL DEFAULT 'active',
            title           TEXT,
            summary         TEXT,
            message_count   INT NOT NULL DEFAULT 0,
            last_message_at TIMESTAMPTZ,
            pinned          BOOLEAN NOT NULL DEFAULT false,
            archived_at     TIMESTAMPTZ,
            deleted_at      TIMESTAMPTZ,
            tags            TEXT[] DEFAULT '{}',
            metadata        JSONB DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_conversations_ws ON conversations(workspace_id)")
    op.execute("CREATE INDEX idx_conversations_user ON conversations(created_by)")
    op.execute(
        """
        CREATE INDEX idx_conversations_last_msg
        ON conversations(workspace_id, last_message_at DESC)
        """
    )
    op.execute("CREATE INDEX idx_conversations_tags ON conversations USING GIN(tags)")

    op.execute(
        """
        CREATE TABLE chat_participants (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            participant_type TEXT NOT NULL,
            user_id         UUID REFERENCES users(id),
            agent_id        UUID,
            role            TEXT,
            joined_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            left_at         TIMESTAMPTZ,
            metadata        JSONB DEFAULT '{}',
            UNIQUE (conversation_id, user_id, agent_id)
        )
        """
    )
    op.execute(
        """
        ALTER TABLE chat_participants
        ADD CONSTRAINT chk_chat_participants_type
        CHECK (participant_type IN ('user', 'agent'))
        """
    )
    op.execute(
        """
        ALTER TABLE chat_participants
        ADD CONSTRAINT chk_chat_participants_identity
        CHECK (
            (participant_type = 'user' AND user_id IS NOT NULL AND agent_id IS NULL)
            OR
            (participant_type = 'agent' AND agent_id IS NOT NULL AND user_id IS NULL)
        )
        """
    )
    op.execute("CREATE INDEX idx_chat_participants_conv ON chat_participants(conversation_id)")
    op.execute("CREATE INDEX idx_chat_participants_user ON chat_participants(user_id)")
    op.execute(
        """
        CREATE UNIQUE INDEX uq_chat_participants_user_active
        ON chat_participants(conversation_id, user_id)
        WHERE user_id IS NOT NULL AND left_at IS NULL
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_chat_participants_agent_active
        ON chat_participants(conversation_id, agent_id)
        WHERE agent_id IS NOT NULL AND left_at IS NULL
        """
    )

    op.execute(
        """
        CREATE TABLE messages (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            request_id      UUID,
            role            message_role NOT NULL,
            sender_user_id  UUID REFERENCES users(id),
            sender_agent_id UUID,
            parent_id       UUID REFERENCES messages(id),
            status          TEXT NOT NULL DEFAULT 'visible',
            stream_status   TEXT NOT NULL DEFAULT 'complete',
            error_text      TEXT,
            text_preview    TEXT,
            metadata        JSONB DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            CHECK (status IN ('visible', 'deleted', 'redacted')),
            CHECK (
                stream_status IN (
                    'created', 'streaming', 'complete',
                    'error', 'cancelled', 'partial'
                )
            )
        )
        """
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT chk_messages_sender_role
        CHECK (
            (
                role IN ('user', 'human_participant')
                AND sender_user_id IS NOT NULL
                AND sender_agent_id IS NULL
            )
            OR
            (
                role IN ('assistant', 'agent', 'tool')
                AND sender_user_id IS NULL
            )
            OR
            (role = 'system' AND sender_user_id IS NULL AND sender_agent_id IS NULL)
        )
        """
    )
    op.execute("CREATE INDEX idx_messages_conv ON messages(conversation_id, created_at)")
    op.execute("CREATE INDEX idx_messages_request ON messages(request_id)")
    op.execute("CREATE INDEX idx_messages_sender_user ON messages(sender_user_id)")
    op.execute(
        """
        CREATE INDEX idx_messages_sender_agent
        ON messages(sender_agent_id)
        WHERE sender_agent_id IS NOT NULL
        """
    )
    op.execute("CREATE INDEX idx_messages_parent ON messages(parent_id)")

    op.execute(
        """
        CREATE TABLE message_parts (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            message_id      UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            ordinal         INT NOT NULL,
            type            message_part_type NOT NULL,
            body            TEXT,
            payload         JSONB DEFAULT '{}',
            tool_call_id    UUID,
            widget_id       UUID,
            attachment_id   UUID,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (message_id, ordinal)
        )
        """
    )
    op.execute("CREATE INDEX idx_message_parts_msg ON message_parts(message_id, ordinal)")
    op.execute("CREATE INDEX idx_message_parts_conv ON message_parts(conversation_id, created_at)")
    op.execute(
        """
        CREATE INDEX idx_message_parts_type
        ON message_parts(type)
        WHERE type IN ('tool_call', 'widget_ref')
        """
    )
    op.execute(
        """
        CREATE INDEX idx_message_parts_tool_call
        ON message_parts(tool_call_id)
        WHERE tool_call_id IS NOT NULL
        """
    )
    op.execute(
        """
        CREATE INDEX idx_message_parts_widget
        ON message_parts(widget_id)
        WHERE widget_id IS NOT NULL
        """
    )
    op.execute(
        """
        CREATE INDEX idx_message_parts_attachment
        ON message_parts(attachment_id)
        WHERE attachment_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_message_parts_attachment")
    op.execute("DROP INDEX IF EXISTS idx_message_parts_widget")
    op.execute("DROP INDEX IF EXISTS idx_message_parts_tool_call")
    op.execute("DROP INDEX IF EXISTS idx_message_parts_type")
    op.execute("DROP INDEX IF EXISTS idx_message_parts_conv")
    op.execute("DROP INDEX IF EXISTS idx_message_parts_msg")
    op.execute("DROP TABLE IF EXISTS message_parts")

    op.execute("DROP INDEX IF EXISTS idx_messages_parent")
    op.execute("DROP INDEX IF EXISTS idx_messages_sender_agent")
    op.execute("DROP INDEX IF EXISTS idx_messages_sender_user")
    op.execute("DROP INDEX IF EXISTS idx_messages_request")
    op.execute("DROP INDEX IF EXISTS idx_messages_conv")
    op.execute("DROP TABLE IF EXISTS messages")

    op.execute("DROP INDEX IF EXISTS uq_chat_participants_agent_active")
    op.execute("DROP INDEX IF EXISTS uq_chat_participants_user_active")
    op.execute("DROP INDEX IF EXISTS idx_chat_participants_user")
    op.execute("DROP INDEX IF EXISTS idx_chat_participants_conv")
    op.execute("DROP TABLE IF EXISTS chat_participants")

    op.execute("DROP INDEX IF EXISTS idx_conversations_tags")
    op.execute("DROP INDEX IF EXISTS idx_conversations_last_msg")
    op.execute("DROP INDEX IF EXISTS idx_conversations_user")
    op.execute("DROP INDEX IF EXISTS idx_conversations_ws")
    op.execute("DROP TABLE IF EXISTS conversations")

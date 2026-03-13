"""Create core extensions and enums

Revision ID: 001_core_enums_extensions
Revises:
Create Date: 2026-03-13
"""

from __future__ import annotations

from alembic import op

revision = "001_core_enums_extensions"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto"')
    op.execute('CREATE EXTENSION IF NOT EXISTS "pg_trgm"')

    op.execute(
        "CREATE TYPE workspace_role AS ENUM ('owner', 'admin', 'member', 'viewer', 'billing')"
    )
    op.execute(
        "CREATE TYPE workspace_plan AS ENUM ('free', 'starter', 'pro', 'business', 'enterprise')"
    )

    op.execute(
        """
        CREATE TYPE linked_account_provider AS ENUM (
            'telegram', 'x', 'discord', 'google', 'apple', 'github', 'custom'
        )
        """
    )
    op.execute(
        "CREATE TYPE linked_account_status AS ENUM ('active', 'revoked', 'expired', 'error')"
    )

    op.execute(
        "CREATE TYPE conversation_type AS ENUM ('agent_chat', 'human_chat', 'mixed', 'system')"
    )
    op.execute("CREATE TYPE conversation_status AS ENUM ('active', 'archived', 'deleted')")

    op.execute(
        """
        CREATE TYPE message_role AS ENUM (
            'user', 'assistant', 'system', 'tool', 'agent', 'human_participant'
        )
        """
    )
    op.execute(
        """
        CREATE TYPE message_part_type AS ENUM (
            'text', 'tool_call', 'tool_result', 'widget_ref',
            'attachment_ref', 'image_ref', 'code', 'error',
            'thinking', 'citation', 'structured_data'
        )
        """
    )

    op.execute(
        """
        CREATE TYPE request_status AS ENUM (
            'pending', 'running', 'streaming', 'awaiting_tool',
            'awaiting_approval', 'completed', 'failed', 'cancelled', 'timeout'
        )
        """
    )
    op.execute(
        """
        CREATE TYPE request_step_type AS ENUM (
            'llm_call', 'tool_call', 'tool_result', 'agent_delegation',
            'human_approval', 'serving_fetch', 'cache_hit', 'policy_check',
            'wallet_action', 'aggregation', 'scoring'
        )
        """
    )
    op.execute(
        """
        CREATE TYPE request_step_status AS ENUM (
            'pending', 'running', 'completed', 'failed', 'skipped', 'timeout'
        )
        """
    )

    op.execute(
        """
        CREATE TYPE widget_type AS ENUM (
            'token_card', 'chart', 'whale_table', 'indicator_pack',
            'portfolio_summary', 'alert_card', 'execution_card',
            'news_digest', 'social_digest', 'risk_card',
            'comparison_table', 'prediction_card', 'agent_card', 'custom'
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TYPE IF EXISTS widget_type")
    op.execute("DROP TYPE IF EXISTS request_step_status")
    op.execute("DROP TYPE IF EXISTS request_step_type")
    op.execute("DROP TYPE IF EXISTS request_status")
    op.execute("DROP TYPE IF EXISTS message_part_type")
    op.execute("DROP TYPE IF EXISTS message_role")
    op.execute("DROP TYPE IF EXISTS conversation_status")
    op.execute("DROP TYPE IF EXISTS conversation_type")
    op.execute("DROP TYPE IF EXISTS linked_account_status")
    op.execute("DROP TYPE IF EXISTS linked_account_provider")
    op.execute("DROP TYPE IF EXISTS workspace_plan")
    op.execute("DROP TYPE IF EXISTS workspace_role")

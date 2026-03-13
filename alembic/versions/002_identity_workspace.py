"""Create identity and workspace tables

Revision ID: 002_identity_workspace
Revises: 001_core_enums_extensions
Create Date: 2026-03-13
"""

from __future__ import annotations

from alembic import op

revision = "002_identity_workspace"
down_revision = "001_core_enums_extensions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE users (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            external_id     TEXT UNIQUE,
            username        TEXT UNIQUE NOT NULL,
            email           TEXT UNIQUE,
            display_name    TEXT NOT NULL,
            avatar_url      TEXT,
            locale          TEXT DEFAULT 'en',
            timezone        TEXT DEFAULT 'UTC',
            status          TEXT NOT NULL DEFAULT 'active',
            onboarding      JSONB DEFAULT '{}',
            preferences     JSONB DEFAULT '{}',
            metadata        JSONB DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )

    op.execute(
        """
        CREATE TABLE workspaces (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name            TEXT NOT NULL,
            slug            TEXT UNIQUE NOT NULL,
            owner_id        UUID NOT NULL REFERENCES users(id),
            plan            workspace_plan NOT NULL DEFAULT 'free',
            settings        JSONB DEFAULT '{}',
            quotas          JSONB DEFAULT '{}',
            metadata        JSONB DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )

    op.execute(
        """
        CREATE TABLE workspace_members (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role            workspace_role NOT NULL DEFAULT 'member',
            permissions     JSONB DEFAULT '{}',
            joined_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (workspace_id, user_id)
        )
        """
    )
    op.execute("CREATE INDEX idx_workspace_members_user ON workspace_members(user_id)")
    op.execute("CREATE INDEX idx_workspace_members_ws ON workspace_members(workspace_id)")

    op.execute(
        """
        CREATE TABLE user_linked_accounts (
            id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            provider            linked_account_provider NOT NULL,
            provider_account_id TEXT NOT NULL,
            username            TEXT,
            display_name        TEXT,
            profile_url         TEXT,
            avatar_url          TEXT,
            status              linked_account_status NOT NULL DEFAULT 'active',
            scopes              JSONB DEFAULT '[]',
            credentials_ref     TEXT,
            linked_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
            last_used_at        TIMESTAMPTZ,
            metadata            JSONB DEFAULT '{}',
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (provider, provider_account_id),
            UNIQUE (user_id, provider)
        )
        """
    )
    op.execute("CREATE INDEX idx_user_linked_accounts_user ON user_linked_accounts(user_id)")
    op.execute(
        "CREATE INDEX idx_user_linked_accounts_provider ON user_linked_accounts(provider, status)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_user_linked_accounts_provider")
    op.execute("DROP INDEX IF EXISTS idx_user_linked_accounts_user")
    op.execute("DROP TABLE IF EXISTS user_linked_accounts")
    op.execute("DROP INDEX IF EXISTS idx_workspace_members_ws")
    op.execute("DROP INDEX IF EXISTS idx_workspace_members_user")
    op.execute("DROP TABLE IF EXISTS workspace_members")
    op.execute("DROP TABLE IF EXISTS workspaces")
    op.execute("DROP TABLE IF EXISTS users")

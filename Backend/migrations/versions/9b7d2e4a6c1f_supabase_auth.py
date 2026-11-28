"""replace custom auth with Supabase Auth profiles

Revision ID: 9b7d2e4a6c1f
Revises: 7231f6607c71
Create Date: 2026-11-28 15:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "9b7d2e4a6c1f"
down_revision: Union[str, None] = "7231f6607c71"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

AUTH_STUB_MESSAGE = (
    "auth.users is missing. Supabase owns this table. On a Supabase project it "
    "already exists; locally create the documented stub with "
    "`docker/init/01-supabase-auth-stub.sql` before running this migration."
)


def upgrade() -> None:
    op.execute(
        f"""
        DO $$ BEGIN
            IF to_regclass('auth.users') IS NULL THEN
                RAISE EXCEPTION '{AUTH_STUB_MESSAGE}';
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (
                SELECT 1 FROM users u
                LEFT JOIN auth.users a ON a.id = u.id
                WHERE a.id IS NULL
            ) THEN
                RAISE EXCEPTION
                    'public.users rows without a matching auth.users row; '
                    'create the Supabase users before applying 9b7d2e4a6c1f';
            END IF;
        END $$;
        """
    )

    # Supabase Auth owns sessions, password resets, recovery codes and
    # failed-attempt throttling. The app keeps only its audit trail.
    op.drop_index("ix_sessions_user_id", table_name="sessions")
    op.drop_index("ix_sessions_absolute_expires_at", table_name="sessions")
    op.drop_table("sessions")
    op.drop_index("ix_password_reset_tokens_user_id", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")
    op.drop_table("recovery_codes")
    op.drop_index("ix_login_attempts_user_attempted_at", table_name="login_attempts")
    op.drop_index("ix_login_attempts_email_attempted_at", table_name="login_attempts")
    op.drop_table("login_attempts")

    op.drop_column("users", "password_hash")
    op.drop_column("users", "totp_secret")
    op.drop_column("users", "totp_enabled_at")
    op.add_column(
        "users",
        sa.Column("mfa_enrolled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_users_auth_user",
        "users",
        "users",
        ["id"],
        ["id"],
        referent_schema="auth",
        ondelete="RESTRICT",
    )

    op.add_column(
        "invites",
        sa.Column("name", sa.Text(), nullable=False, server_default=""),
    )
    op.alter_column("invites", "name", server_default=None)


def downgrade() -> None:
    op.drop_constraint("fk_users_auth_user", "users", type_="foreignkey")
    op.drop_column("users", "last_seen_at")
    op.drop_column("users", "mfa_enrolled_at")
    op.add_column(
        "users",
        sa.Column("totp_enabled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("totp_secret", sa.Text(), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("password_hash", sa.Text(), nullable=False, server_default=""),
    )
    op.alter_column("users", "password_hash", server_default=None)

    op.drop_column("invites", "name")

    op.create_table(
        "login_attempts",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("succeeded", sa.Boolean(), nullable=False),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column(
            "attempted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_login_attempts_email_attempted_at",
        "login_attempts",
        ["email", "attempted_at"],
        unique=False,
    )
    op.create_index(
        "ix_login_attempts_user_attempted_at",
        "login_attempts",
        ["user_id", "attempted_at"],
        unique=False,
    )
    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "ix_password_reset_tokens_user_id",
        "password_reset_tokens",
        ["user_id"],
        unique=False,
    )
    op.create_table(
        "recovery_codes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "code_hash", name="uq_recovery_codes_user_hash"),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("absolute_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "absolute_expires_at > created_at "
            "AND absolute_expires_at <= created_at + INTERVAL '7 days'",
            name="ck_sessions_absolute_cap",
        ),
        sa.CheckConstraint("last_seen_at >= created_at", name="ck_sessions_last_seen"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "ix_sessions_absolute_expires_at",
        "sessions",
        ["absolute_expires_at"],
        unique=False,
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"], unique=False)

    for table in ("login_attempts", "password_reset_tokens", "recovery_codes", "sessions"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")

"""Add telegram_accounts table.

Revision ID: 0002_telegram_accounts
Revises: 0001_initial_auth_and_core
Create Date: 2026-12-31
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_telegram_accounts"
down_revision: Union[str, None] = "0001_initial_auth_and_core"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "telegram_accounts",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tg_user_id", sa.BigInteger(), nullable=True),
        sa.Column("username", sa.String(length=128), nullable=True),
        sa.Column("phone_masked", sa.String(length=32), nullable=False),
        sa.Column("encrypted_session", sa.Text(), nullable=False),
        sa.Column("encryption_key_version", sa.String(length=16), nullable=False, server_default="v1"),
        sa.Column("is_premium", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("max_upload_bytes", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="connected"),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_telegram_accounts_owner_id", "telegram_accounts", ["owner_id"], unique=True)
    op.create_index("ix_telegram_accounts_tg_user_id", "telegram_accounts", ["tg_user_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_telegram_accounts_tg_user_id", table_name="telegram_accounts")
    op.drop_index("ix_telegram_accounts_owner_id", table_name="telegram_accounts")
    op.drop_table("telegram_accounts")

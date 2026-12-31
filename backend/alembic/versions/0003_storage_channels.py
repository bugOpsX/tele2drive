"""Add storage_channels table.

Revision ID: 0003_storage_channels
Revises: 0002_telegram_accounts
Create Date: 2026-12-31
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_storage_channels"
down_revision: Union[str, None] = "0002_telegram_accounts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "storage_channels",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "telegram_account_id",
            sa.Uuid(),
            sa.ForeignKey("telegram_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tg_channel_id", sa.BigInteger(), nullable=False),
        sa.Column("tg_access_hash", sa.BigInteger(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("is_private", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_active_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("permission_status", sa.String(length=32), nullable=False, server_default="verified"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("owner_id", "tg_channel_id", name="uq_storage_channels_owner_tg_channel"),
    )
    op.create_index("ix_storage_channels_owner_id", "storage_channels", ["owner_id"], unique=False)
    op.create_index(
        "ix_storage_channels_telegram_account_id",
        "storage_channels",
        ["telegram_account_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_storage_channels_telegram_account_id", table_name="storage_channels")
    op.drop_index("ix_storage_channels_owner_id", table_name="storage_channels")
    op.drop_table("storage_channels")

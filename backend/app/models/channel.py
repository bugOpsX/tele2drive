import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class StorageChannel(Base):
    __tablename__ = "storage_channels"
    __table_args__ = (
        UniqueConstraint("owner_id", "tg_channel_id", name="uq_storage_channels_owner_tg_channel"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    telegram_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("telegram_accounts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tg_channel_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tg_access_hash: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    is_private: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    permission_status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

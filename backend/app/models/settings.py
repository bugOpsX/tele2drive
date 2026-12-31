import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class OwnerSettings(Base):
    __tablename__ = "owner_settings"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    preferred_chunk_bytes: Mapped[int] = mapped_column(
        BigInteger, default=512 * 1024 * 1024, nullable=False
    )
    staging_retention_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    theme_preference: Mapped[str] = mapped_column(String(16), default="system", nullable=False)
    max_concurrent_transfers: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

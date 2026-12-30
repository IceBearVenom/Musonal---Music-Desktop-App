from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class QueueMetaRecord(Base):
    """Singleton row (id=1) storing playback queue settings and the active track index."""

    __tablename__ = "queue_meta"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    current_index: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    repeat_mode: Mapped[str] = mapped_column(String(8), nullable=False, default="off")
    shuffle: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auto_related: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class QueueItemRecord(Base):
    """Ordered tracks persisted in the playback queue."""

    __tablename__ = "queue_items"

    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    queue_item_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    video_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    artist: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    duration: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    thumbnail: Mapped[str | None] = mapped_column(String(2048), nullable=True, default=None)

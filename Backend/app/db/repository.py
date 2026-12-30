from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import QueueItemRecord, QueueMetaRecord
from app.db.session import SessionLocal
from app.schemas.base import RepeatMode
from app.schemas.queue import QueueItem

_VALID_REPEAT: set[str] = {"off", "all", "one"}


@dataclass
class PersistedQueueState:
    items: list[QueueItem]
    current_index: int | None
    repeat_mode: RepeatMode
    shuffle: bool
    auto_related: bool


def load_queue_state(
    session_factory: sessionmaker[Session] = SessionLocal,
) -> PersistedQueueState | None:
    with session_factory() as session:
        meta = session.get(QueueMetaRecord, 1)
        rows = session.scalars(
            select(QueueItemRecord).order_by(QueueItemRecord.position.asc())
        ).all()

    if meta is None and not rows:
        return None

    items = [
        QueueItem(
            id=row.video_id,
            title=row.title,
            artist=row.artist,
            duration=row.duration,
            thumbnail=row.thumbnail,
            queue_item_id=row.queue_item_id,
        )
        for row in rows
    ]

    idx = meta.current_index if meta is not None else None
    if idx is not None and not (0 <= idx < len(items)):
        idx = 0 if items else None

    repeat_raw = meta.repeat_mode if meta is not None else "off"
    repeat_mode: RepeatMode = repeat_raw if repeat_raw in _VALID_REPEAT else "off"

    return PersistedQueueState(
        items=items,
        current_index=idx,
        repeat_mode=repeat_mode,
        shuffle=bool(meta.shuffle) if meta is not None else False,
        auto_related=bool(meta.auto_related) if meta is not None else True,
    )


def save_queue_state(
    snapshot: dict,
    session_factory: sessionmaker[Session] = SessionLocal,
) -> None:
    items = snapshot.get("items") or []
    with session_factory() as session:
        with session.begin():
            meta = session.get(QueueMetaRecord, 1)
            if meta is None:
                meta = QueueMetaRecord(id=1)
                session.add(meta)

            meta.current_index = snapshot.get("current_index")
            meta.repeat_mode = snapshot.get("repeat_mode", "off")
            meta.shuffle = bool(snapshot.get("shuffle", False))
            meta.auto_related = bool(snapshot.get("auto_related", True))
            meta.updated_at = datetime.now(timezone.utc)

            session.execute(delete(QueueItemRecord))
            session.add_all(
                [
                    QueueItemRecord(
                        position=position,
                        queue_item_id=item["queue_item_id"],
                        video_id=item["id"],
                        title=item["title"],
                        artist=item.get("artist", ""),
                        duration=item.get("duration"),
                        thumbnail=item.get("thumbnail"),
                    )
                    for position, item in enumerate(items)
                ]
            )

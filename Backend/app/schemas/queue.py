from uuid import uuid4

from pydantic import Field

from app.schemas.base import CamelModel, RepeatMode
from app.schemas.track import Track


class QueueItem(Track, CamelModel):
    queue_item_id: str = Field(default_factory=lambda: uuid4().hex)


class QueueState(CamelModel):
    items: list[QueueItem]
    current_index: int | None
    current_item: QueueItem | None
    repeat_mode: RepeatMode
    shuffle: bool
    auto_related: bool


class QueueResponse(QueueState):
    stream_url: str | None = None


class QueueSettings(CamelModel):
    repeat_mode: RepeatMode | None = None
    shuffle: bool | None = None
    auto_related: bool | None = None

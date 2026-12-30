from fastapi import APIRouter, HTTPException

from app.schemas.queue import QueueResponse, QueueSettings, QueueState
from app.schemas.track import Track
from app.services.queue_service import queue_service

# Plain `def` (not async) on purpose: FastAPI runs these in a threadpool,
# so blocking calls (ytmusicapi, yt-dlp) don't freeze the event loop.

router = APIRouter(prefix="/queue", tags=["queue"])


@router.get("", response_model=QueueState)
def get_queue():
    return queue_service.get_state()


@router.post("/play", response_model=QueueResponse)
def play(
    body: Track | list[Track],
    replace: bool = True,  # False = insert after the current track instead of replacing the queue
    autofill: bool = False,  # single track only: append its related songs
    fresh: bool = False,
):
    tracks = list(body) if isinstance(body, list) else [body]
    if not tracks:
        raise HTTPException(status_code=422, detail="no tracks")
    return queue_service.play(tracks, replace=replace, autofill=autofill, fresh=fresh)


@router.post("/add", response_model=QueueState)
def add(track: Track, play_next: bool = False):
    return queue_service.add(track, play_next=play_next)


@router.post("/next", response_model=QueueResponse)
def next_track(fresh: bool = False):
    return queue_service.next_track(fresh=fresh)


@router.post("/prev", response_model=QueueResponse)
def prev_track(fresh: bool = False):
    return queue_service.prev_track(fresh=fresh)


@router.post("/jump/{queue_item_id}", response_model=QueueResponse)
def jump(queue_item_id: str, fresh: bool = False):
    try:
        return queue_service.jump(queue_item_id, fresh=fresh)
    except LookupError:
        raise HTTPException(status_code=404, detail="not in queue")


@router.post("/remove/{queue_item_id}", response_model=QueueState)
def remove(queue_item_id: str):
    try:
        return queue_service.remove(queue_item_id)
    except LookupError:
        raise HTTPException(status_code=404, detail="not in queue")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/clear", response_model=QueueState)
def clear(keep_current: bool = True):
    return queue_service.clear(keep_current=keep_current)


@router.post("/settings", response_model=QueueState)
def settings(body: QueueSettings):
    return queue_service.update_settings(body)

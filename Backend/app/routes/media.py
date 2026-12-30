from fastapi import APIRouter

from app.services.stream import resolve_stream
from app.services.ytmusic import search_tracks

# Plain `def` (not async) on purpose: FastAPI runs these in a threadpool,
# so blocking calls (ytmusicapi, yt-dlp) don't freeze the event loop.

router = APIRouter(tags=["media"])


@router.get("/search")
def search(q: str = ""):
    return search_tracks(q)


@router.get("/stream/{video_id}")
def stream(video_id: str, fresh: bool = False):
    return {"url": resolve_stream(video_id, fresh)}

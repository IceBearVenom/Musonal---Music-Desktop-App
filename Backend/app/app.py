import sys
import random
import re
import threading
import time
from typing import Literal
from uuid import uuid4

import uvicorn
import yt_dlp
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from ytmusicapi import YTMusic

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # localhost-only service, so permissive is fine
    allow_methods=["*"],
    allow_headers=["*"],
)
yt = YTMusic()

YDL_OPTS = {
    "format": "bestaudio[ext=m4a]/bestaudio/best",
    "quiet": True,
    "noplaylist": True,
    "skip_download": True,
}

STREAM_TTL = 60 * 60 * 4  # googlevideo URLs expire after ~6h
_stream_cache: dict[str, tuple[str, float]] = {}

RELATED_BATCH = 20  # max tracks appended per end-of-queue fetch

RepeatMode = Literal["off", "all", "one"]


# ---------- models ----------


class Track(BaseModel):
    """Shape the frontend sends (and /search returns)."""

    id: str
    title: str
    artist: str = ""
    duration: int | None = None
    thumbnail: str | None = None


class CamelModel(BaseModel):
    """Python stays snake_case, JSON out/in is camelCase."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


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


# ---------- ytmusic / stream helpers ----------


def best_thumb(thumbs, size: int = 544):
    if not thumbs:
        return None
    url = thumbs[-1]["url"]
    # lh3.googleusercontent.com urls end in "=w60-h60-l90-rj"; request a bigger square instead
    return re.sub(r"=w\d+-h\d+", f"=w{size}-h{size}", url)


def to_track(r: dict) -> dict | None:
    if not r.get("videoId"):
        return None
    return {
        "id": r["videoId"],
        "title": r.get("title", ""),
        "artist": ", ".join(a["name"] for a in r.get("artists") or []),
        "duration": r.get("duration_seconds"),  # may be None for related items
        "thumbnail": best_thumb(r.get("thumbnails")),
    }


def related_tracks(video_id: str) -> list[dict]:
    """First section of get_song_related ("You might also like")."""
    watch = yt.get_watch_playlist(videoId=video_id, limit=1)
    browse_id = watch.get("related")
    if not browse_id:
        return []
    sections = yt.get_song_related(browse_id)
    if not sections:
        return []
    contents = sections[0].get("contents")
    if not isinstance(contents, list):
        return []
    return [t for t in map(to_track, contents) if t]


def resolve_stream(video_id: str, fresh: bool = False) -> str:
    now = time.time()
    hit = _stream_cache.get(video_id)
    if hit and hit[1] > now and not fresh:
        return hit[0]

    try:
        with yt_dlp.YoutubeDL(YDL_OPTS) as ydl:
            info = ydl.extract_info(
                f"https://music.youtube.com/watch?v={video_id}", download=False
            )
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

    url = info["url"]
    _stream_cache[video_id] = (url, now + STREAM_TTL)
    return url


# ---------- queue ----------


class PlayQueue:
    """Plain state + rules. No locking and no I/O; the routes handle both."""

    def __init__(self) -> None:
        self.items: list[QueueItem] = []
        self.index: int | None = None  # None = nothing playing (empty or stopped)
        self.repeat: RepeatMode = "off"
        self.shuffle = False
        self.auto_related = True  # at the end of the queue, keep going with related songs
        self.history: list[str] = []  # queue_item_ids we navigated away from (for prev)
        self.played: set[str] = set()  # shuffle: items already heard this cycle

    @property
    def current(self) -> QueueItem | None:
        return self.items[self.index] if self.index is not None else None

    def snapshot(self) -> dict:
        return QueueState(
            items=self.items,
            current_index=self.index,
            current_item=self.current,
            repeat_mode=self.repeat,
            shuffle=self.shuffle,
            auto_related=self.auto_related,
        ).model_dump()  # plain dicts, so it's a safe copy to use after the lock is released

    # -- internals --

    def _remember(self, item: QueueItem) -> None:
        self.history.append(item.queue_item_id)
        del self.history[:-200]

    def _go(self, idx: int) -> None:
        cur = self.current
        if cur is not None and idx != self.index:
            self._remember(cur)
        self.index = idx
        self.played.add(self.items[idx].queue_item_id)

    def _next_index(self) -> int | None:
        n = len(self.items)
        if n == 0:
            return None
        if self.repeat == "one" and self.index is not None:
            return self.index

        if self.shuffle:
            cur = self.current.queue_item_id if self.current else None
            pool = [i for i, it in enumerate(self.items) if it.queue_item_id not in self.played]
            if not pool:
                if self.repeat != "all":
                    return None
                self.played = {cur} if cur else set()  # start a new shuffle cycle
                pool = [i for i, it in enumerate(self.items) if it.queue_item_id != cur]
                if not pool:
                    return self.index  # single-item queue
            return random.choice(pool)

        nxt = 0 if self.index is None else self.index + 1
        if nxt >= n:
            return 0 if self.repeat == "all" else None
        return nxt

    def _find(self, queue_item_id: str) -> int:
        for i, it in enumerate(self.items):
            if it.queue_item_id == queue_item_id:
                return i
        raise LookupError(queue_item_id)

    # -- operations --

    def stop(self) -> None:
        if self.current is not None:
            self._remember(self.current)  # so prev can resume the last track
        self.index = None
        self.played.clear()

    def play(self, tracks: list[Track], replace: bool = True) -> QueueItem | None:
        new = [QueueItem(**t.model_dump()) for t in tracks]
        if replace:
            self.items, self.index = new, None
            self.history.clear()
            self.played.clear()
            at = 0
        else:  # insert right after the current track and jump to it
            at = self.index + 1 if self.index is not None else len(self.items)
            self.items[at:at] = new
        self._go(at)
        return self.current

    def add(self, track: Track, play_next: bool = False) -> None:
        at = self.index + 1 if play_next and self.index is not None else len(self.items)
        self.items.insert(at, QueueItem(**track.model_dump()))

    def advance(self, stop: bool = True) -> QueueItem | None:
        """Move to the next track. At the end: stop (default) or leave state untouched."""
        idx = self._next_index()
        if idx is None:
            if stop:
                self.stop()
            return None
        self._go(idx)
        return self.current

    def related_anchors(self, n: int = 3) -> list[str]:
        """Video ids to ask for related songs: current track first, then newest items."""
        order = ([self.current] if self.current else []) + self.items[::-1]
        out: list[str] = []
        for it in order:
            if it.id not in out:
                out.append(it.id)
        return out[:n]

    def extend_and_go(self, tracks: list[Track]) -> QueueItem | None:
        """Append tracks that aren't queued yet and jump to the first new one."""
        have = {it.id for it in self.items}
        new: list[QueueItem] = []
        for t in tracks:
            if t.id not in have:
                have.add(t.id)
                new.append(QueueItem(**t.model_dump()))
        if not new:
            return None
        first = len(self.items)
        self.items.extend(new)
        self._go(first)  # records history + played
        return self.current

    def back(self) -> QueueItem | None:
        pos = {it.queue_item_id: i for i, it in enumerate(self.items)}
        while self.history:
            i = pos.get(self.history.pop())
            if i is not None:  # skip ids that were removed
                self.index = i
                self.played.add(self.items[i].queue_item_id)
                return self.current
        if self.index is None:
            return None
        if self.repeat == "all" and not self.shuffle and self.index == 0 and len(self.items) > 1:
            self._go(len(self.items) - 1)  # wrap to the end
        return self.current  # otherwise: nothing earlier, restart the current track

    def jump(self, queue_item_id: str) -> QueueItem | None:
        self._go(self._find(queue_item_id))
        return self.current

    def remove(self, queue_item_id: str) -> None:
        i = self._find(queue_item_id)
        if i == self.index:
            raise ValueError("can't remove the playing item")
        del self.items[i]
        if self.index is not None and i < self.index:
            self.index -= 1

    def clear(self, keep_current: bool = True) -> None:
        cur = self.current
        self.history.clear()
        self.played.clear()
        if keep_current and cur is not None:
            self.items, self.index = [cur], 0
            self.played.add(cur.queue_item_id)
        else:
            self.items, self.index = [], None


Q = PlayQueue()
_lock = threading.RLock()


def _respond(item: QueueItem | None, snap: dict, fresh: bool = False) -> QueueResponse:
    # resolved OUTSIDE the lock: yt-dlp can take seconds and would block every other queue call
    url = resolve_stream(item.id, fresh) if item else None
    return QueueResponse(**snap, stream_url=url)


def _fetch_related(anchor_ids: list[str], known: set[str]) -> list[Track]:
    """Related songs not already queued, from the first anchor that yields any. Never raises."""
    for vid in anchor_ids:
        try:
            found = [Track(**t) for t in related_tracks(vid) if t["id"] not in known]
        except Exception:
            continue
        if found:
            return found[:RELATED_BATCH]
    return []


# ---------- routes ----------
# plain `def` (not async) on purpose: FastAPI runs these in a threadpool,
# so blocking calls (ytmusicapi, yt-dlp) don't freeze the event loop


@app.get("/search")
def search(q: str = ""):
    q = q.strip()
    if not q:
        return []
    results = yt.search(q, filter="songs", limit=10)
    return [t for t in map(to_track, results) if t]


@app.get("/stream/{video_id}")
def stream(video_id: str, fresh: bool = False):
    return {"url": resolve_stream(video_id, fresh)}


@app.get("/queue", response_model=QueueState)
def get_queue():
    with _lock:
        return QueueState(**Q.snapshot())


@app.post("/queue/play", response_model=QueueResponse)
def play(
    body: Track | list[Track],
    replace: bool = True,  # False = insert after the current track instead of replacing the queue
    autofill: bool = False,  # single track only: append its related songs
    fresh: bool = False,
):
    tracks = list(body) if isinstance(body, list) else [body]
    if not tracks:
        raise HTTPException(status_code=422, detail="no tracks")

    if autofill and len(tracks) == 1:
        try:  # slow ytmusicapi calls happen before taking the lock
            seen = {tracks[0].id}
            for t in related_tracks(tracks[0].id):
                if t["id"] not in seen:
                    seen.add(t["id"])
                    tracks.append(Track(**t))
        except Exception:
            pass  # autofill is best-effort

    with _lock:
        item = Q.play(tracks, replace)
        snap = Q.snapshot()
    return _respond(item, snap, fresh)


@app.post("/queue/add", response_model=QueueState)
def add(track: Track, play_next: bool = False):
    with _lock:
        Q.add(track, play_next)
        return QueueState(**Q.snapshot())


@app.post("/queue/next", response_model=QueueResponse)
def next_track(fresh: bool = False):
    anchors: list[str] = []
    known: set[str] = set()
    ended_id: str | None = None

    with _lock:
        # don't stop at the end yet if we're allowed to fetch related songs
        item = Q.advance(stop=not Q.auto_related)
        if item is None and Q.auto_related and Q.items:
            anchors = Q.related_anchors()
            known = {it.id for it in Q.items}
            ended_id = Q.current.queue_item_id if Q.current else None
        snap = Q.snapshot()

    if anchors:
        found = _fetch_related(anchors, known)  # slow ytmusicapi calls, outside the lock
        with _lock:
            now_id = Q.current.queue_item_id if Q.current else None
            if now_id == ended_id:
                item = Q.extend_and_go(found)  # dedupes again against the live queue
                if item is None:
                    Q.stop()  # nothing new / fetch failed -> stop cleanly
            else:
                item = Q.current  # queue changed while fetching: leave it alone
            snap = Q.snapshot()

    return _respond(item, snap, fresh)


@app.post("/queue/prev", response_model=QueueResponse)
def prev_track(fresh: bool = False):
    with _lock:
        item = Q.back()
        snap = Q.snapshot()
    return _respond(item, snap, fresh)


@app.post("/queue/jump/{queue_item_id}", response_model=QueueResponse)
def jump(queue_item_id: str, fresh: bool = False):
    with _lock:
        try:
            item = Q.jump(queue_item_id)
        except LookupError:
            raise HTTPException(status_code=404, detail="not in queue")
        snap = Q.snapshot()
    return _respond(item, snap, fresh)


@app.post("/queue/remove/{queue_item_id}", response_model=QueueState)
def remove(queue_item_id: str):
    with _lock:
        try:
            Q.remove(queue_item_id)
        except LookupError:
            raise HTTPException(status_code=404, detail="not in queue")
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e))
        return QueueState(**Q.snapshot())


@app.post("/queue/clear", response_model=QueueState)
def clear(keep_current: bool = True):
    with _lock:
        Q.clear(keep_current)
        return QueueState(**Q.snapshot())


@app.post("/queue/settings", response_model=QueueState)
def settings(s: QueueSettings):
    with _lock:
        if s.repeat_mode is not None:
            Q.repeat = s.repeat_mode
        if s.auto_related is not None:
            Q.auto_related = s.auto_related
        if s.shuffle is not None:
            if s.shuffle and not Q.shuffle:  # new shuffle cycle starts from the current track
                Q.played = {Q.current.queue_item_id} if Q.current else set()
            Q.shuffle = s.shuffle
        return QueueState(**Q.snapshot())

def _exit_when_parent_dies():
    """Tauri holds our stdin open; when the app dies (even a hard kill) it hits EOF."""
    try:
        while sys.stdin.buffer.read(1024):
            pass
    except Exception:
        pass
    os._exit(0)


if __name__ == "__main__":
    # opt-in flag, so running `uv run app/app.py` in dev is unaffected
    if "--watch-stdin" in sys.argv:
        threading.Thread(target=_exit_when_parent_dies, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=5757)
import logging
import threading

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import RELATED_BATCH
from app.db.repository import load_queue_state, save_queue_state
from app.db.session import SessionLocal, init_db
from app.schemas.queue import QueueItem, QueueResponse, QueueSettings, QueueState
from app.schemas.track import Track
from app.services.play_queue import PlayQueue
from app.services.stream import resolve_stream
from app.services.ytmusic import related_tracks

logger = logging.getLogger(__name__)


class QueueService:
    """Thread-safe coordinator around PlayQueue with SQLite persistence; keeps slow I/O off-lock."""

    def __init__(
        self,
        queue: PlayQueue | None = None,
        session_factory: sessionmaker[Session] | None = SessionLocal,
        load_persisted: bool = True,
    ) -> None:
        self._queue = queue or PlayQueue()
        self._lock = threading.RLock()
        self._session_factory = session_factory
        if load_persisted and self._session_factory is not None:
            self.load_from_db()

    def load_from_db(self) -> None:
        if self._session_factory is None:
            return
        try:
            init_db(self._session_factory.kw.get("bind"))
            saved = load_queue_state(self._session_factory)
            if saved is None:
                return
            with self._lock:
                self._queue.restore(
                    items=saved.items,
                    current_index=saved.current_index,
                    repeat_mode=saved.repeat_mode,
                    shuffle=saved.shuffle,
                    auto_related=saved.auto_related,
                )
        except Exception:
            logger.exception("Failed to load persisted queue state")

    def _persist_locked(self, snap: dict) -> None:
        if self._session_factory is None:
            return
        try:
            save_queue_state(snap, self._session_factory)
        except Exception:
            logger.exception("Failed to save queue state")

    @staticmethod
    def _respond(item: QueueItem | None, snap: dict, fresh: bool = False) -> QueueResponse:
        # Resolved OUTSIDE the lock: yt-dlp can take seconds and would block other queue calls.
        url = resolve_stream(item.id, fresh) if item else None
        return QueueResponse(**snap, stream_url=url)

    @staticmethod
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

    def get_state(self) -> QueueState:
        with self._lock:
            return QueueState(**self._queue.snapshot())

    def play(
        self,
        tracks: list[Track],
        replace: bool = True,
        autofill: bool = False,
        fresh: bool = False,
    ) -> QueueResponse:
        queue_tracks = list(tracks)
        if autofill and len(queue_tracks) == 1:
            try:  # slow ytmusicapi calls happen before taking the lock
                seen = {queue_tracks[0].id}
                for track in related_tracks(queue_tracks[0].id):
                    if track["id"] not in seen:
                        seen.add(track["id"])
                        queue_tracks.append(Track(**track))
            except Exception:
                pass  # autofill is best-effort

        with self._lock:
            item = self._queue.play(queue_tracks, replace)
            snap = self._queue.snapshot()
            self._persist_locked(snap)
        return self._respond(item, snap, fresh)

    def add(self, track: Track, play_next: bool = False) -> QueueState:
        with self._lock:
            self._queue.add(track, play_next)
            snap = self._queue.snapshot()
            self._persist_locked(snap)
            return QueueState(**snap)

    def next_track(self, fresh: bool = False) -> QueueResponse:
        anchors: list[str] = []
        known: set[str] = set()
        ended_id: str | None = None

        with self._lock:
            # Don't stop at the end yet if we're allowed to fetch related songs.
            item = self._queue.advance(stop=not self._queue.auto_related)
            if item is None and self._queue.auto_related and self._queue.items:
                anchors = self._queue.related_anchors()
                known = {it.id for it in self._queue.items}
                ended_id = self._queue.current.queue_item_id if self._queue.current else None
            snap = self._queue.snapshot()
            if not anchors:
                self._persist_locked(snap)

        if anchors:
            found = self._fetch_related(anchors, known)  # slow ytmusicapi calls, outside the lock
            with self._lock:
                now_id = self._queue.current.queue_item_id if self._queue.current else None
                if now_id == ended_id:
                    item = self._queue.extend_and_go(found)  # dedupes again against live queue
                    if item is None:
                        self._queue.stop()  # nothing new / fetch failed -> stop cleanly
                else:
                    item = self._queue.current  # queue changed while fetching: leave it alone
                snap = self._queue.snapshot()
                self._persist_locked(snap)

        return self._respond(item, snap, fresh)

    def prev_track(self, fresh: bool = False) -> QueueResponse:
        with self._lock:
            item = self._queue.back()
            snap = self._queue.snapshot()
            self._persist_locked(snap)
        return self._respond(item, snap, fresh)

    def jump(self, queue_item_id: str, fresh: bool = False) -> QueueResponse:
        with self._lock:
            item = self._queue.jump(queue_item_id)
            snap = self._queue.snapshot()
            self._persist_locked(snap)
        return self._respond(item, snap, fresh)

    def remove(self, queue_item_id: str) -> QueueState:
        with self._lock:
            self._queue.remove(queue_item_id)
            snap = self._queue.snapshot()
            self._persist_locked(snap)
            return QueueState(**snap)

    def clear(self, keep_current: bool = True) -> QueueState:
        with self._lock:
            self._queue.clear(keep_current)
            snap = self._queue.snapshot()
            self._persist_locked(snap)
            return QueueState(**snap)

    def update_settings(self, settings: QueueSettings) -> QueueState:
        with self._lock:
            if settings.repeat_mode is not None:
                self._queue.repeat = settings.repeat_mode
            if settings.auto_related is not None:
                self._queue.auto_related = settings.auto_related
            if settings.shuffle is not None:
                if settings.shuffle and not self._queue.shuffle:
                    # New shuffle cycle starts from the current track.
                    self._queue.played = (
                        {self._queue.current.queue_item_id} if self._queue.current else set()
                    )
                self._queue.shuffle = settings.shuffle
            snap = self._queue.snapshot()
            self._persist_locked(snap)
            return QueueState(**snap)


queue_service = QueueService()

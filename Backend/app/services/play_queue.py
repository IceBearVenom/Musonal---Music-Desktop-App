import random

from app.core.config import HISTORY_LIMIT
from app.schemas.base import RepeatMode
from app.schemas.queue import QueueItem, QueueState
from app.schemas.track import Track


class PlayQueue:
    """Plain state + rules. No locking and no I/O; QueueService handles both."""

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
        del self.history[:-HISTORY_LIMIT]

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

    def restore(
        self,
        items: list[QueueItem],
        current_index: int | None,
        repeat_mode: RepeatMode,
        shuffle: bool,
        auto_related: bool,
    ) -> None:
        """Hydrate queue state loaded from persistent storage."""
        self.items = list(items)
        self.index = (
            current_index
            if current_index is not None and 0 <= current_index < len(self.items)
            else None
        )
        self.repeat = repeat_mode
        self.shuffle = shuffle
        self.auto_related = auto_related
        self.history.clear()
        self.played = {self.current.queue_item_id} if self.current is not None else set()

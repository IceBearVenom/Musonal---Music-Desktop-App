import time

import yt_dlp

from app.core.config import STREAM_TTL, YDL_OPTS

_stream_cache: dict[str, tuple[str, float]] = {}


class StreamResolutionError(RuntimeError):
    """Raised when yt-dlp fails to extract an audio stream URL."""


def resolve_stream(video_id: str, fresh: bool = False) -> str:
    now = time.time()
    if fresh:
        _stream_cache.pop(video_id, None)
    else:
        hit = _stream_cache.get(video_id)
        if hit and hit[1] > now:
            return hit[0]

    try:
        with yt_dlp.YoutubeDL(YDL_OPTS) as ydl:
            info = ydl.extract_info(
                f"https://music.youtube.com/watch?v={video_id}", download=False
            )
    except Exception as exc:
        raise StreamResolutionError(str(exc)) from exc

    url = info["url"]
    _stream_cache[video_id] = (url, now + STREAM_TTL)
    return url

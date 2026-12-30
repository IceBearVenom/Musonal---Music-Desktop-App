import re

from ytmusicapi import YTMusic

from app.core.config import SEARCH_LIMIT

yt = YTMusic()


def best_thumb(thumbs: list[dict] | None, size: int = 544) -> str | None:
    if not thumbs:
        return None
    url = thumbs[-1]["url"]
    # lh3.googleusercontent.com urls end in "=w60-h60-l90-rj"; request a bigger square instead
    return re.sub(r"=w\d+-h\d+", f"=w{size}-h{size}", url)


def to_track(raw: dict) -> dict | None:
    if not raw.get("videoId"):
        return None
    return {
        "id": raw["videoId"],
        "title": raw.get("title", ""),
        "artist": ", ".join(a["name"] for a in raw.get("artists") or []),
        "duration": raw.get("duration_seconds"),  # may be None for related items
        "thumbnail": best_thumb(raw.get("thumbnails")),
    }


def search_tracks(query: str, limit: int = SEARCH_LIMIT) -> list[dict]:
    query = query.strip()
    if not query:
        return []
    results = yt.search(query, filter="songs", limit=limit)
    return [t for t in map(to_track, results) if t]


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

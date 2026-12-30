from pydantic import BaseModel


class Track(BaseModel):
    """Shape the frontend sends (and /search returns)."""

    id: str
    title: str
    artist: str = ""
    duration: int | None = None
    thumbnail: str | None = None

import os
import sys
from pathlib import Path

HOST = "127.0.0.1"
PORT = 5757

# Localhost-only service, so permissive CORS is fine.
CORS_ALLOW_ORIGINS = ["*"]
CORS_ALLOW_METHODS = ["*"]
CORS_ALLOW_HEADERS = ["*"]

YDL_OPTS = {
    "format": "bestaudio[ext=m4a]/bestaudio/best",
    "quiet": True,
    "noplaylist": True,
    "skip_download": True,
}

STREAM_TTL = 60 * 60 * 4  # googlevideo URLs expire after ~6h
RELATED_BATCH = 20  # max tracks appended per end-of-queue fetch
SEARCH_LIMIT = 10
HISTORY_LIMIT = 200


def _resolve_db_path() -> Path:
    if env_path := os.environ.get("MUSONAL_DB_PATH"):
        return Path(env_path)
    # Installed `.exe` may live under read-only Program Files, so store DB in LocalAppData.
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
        return base / "Musonal" / "musonal.db"
    # In dev, keep the SQLite file inside Backend/ for easy inspection.
    return Path(__file__).resolve().parents[2] / "musonal.db"


DB_PATH = _resolve_db_path()

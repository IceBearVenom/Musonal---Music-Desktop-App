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

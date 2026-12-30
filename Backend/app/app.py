import sys
from pathlib import Path

# Allow running `uv run app/app.py` directly without `app.py` shadowing the `app` package.
if __name__ == "__main__" and not __package__ and not getattr(sys, "frozen", False):
    _app_dir = str(Path(__file__).resolve().parent)
    _backend_dir = str(Path(__file__).resolve().parent.parent)
    if _app_dir in sys.path:
        sys.path.remove(_app_dir)
    if _backend_dir not in sys.path:
        sys.path.insert(0, _backend_dir)

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import (
    CORS_ALLOW_HEADERS,
    CORS_ALLOW_METHODS,
    CORS_ALLOW_ORIGINS,
    HOST,
    PORT,
)
from app.core.lifecycle import watch_stdin_if_requested
from app.db.session import init_db
from app.routes import api_router
from app.services.stream import StreamResolutionError


def create_app() -> FastAPI:
    init_db()
    application = FastAPI(title="Musonal Backend")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ALLOW_ORIGINS,
        allow_methods=CORS_ALLOW_METHODS,
        allow_headers=CORS_ALLOW_HEADERS,
    )

    @application.exception_handler(StreamResolutionError)
    def _handle_stream_error(_request: Request, exc: StreamResolutionError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    application.include_router(api_router)
    return application


app = create_app()


if __name__ == "__main__":
    watch_stdin_if_requested()
    uvicorn.run(app, host=HOST, port=PORT)

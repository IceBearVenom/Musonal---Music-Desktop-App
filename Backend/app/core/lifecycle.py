import os
import sys
import threading


def _exit_when_parent_dies() -> None:
    """Tauri holds our stdin open; when the app dies (even a hard kill) it hits EOF."""
    try:
        while sys.stdin.buffer.read(1024):
            pass
    except Exception:
        pass
    os._exit(0)


def watch_stdin_if_requested(argv: list[str] | None = None) -> None:
    """Opt-in parent-exit watcher so running `uv run app/app.py` in dev is unaffected."""
    args = sys.argv if argv is None else argv
    if "--watch-stdin" in args:
        threading.Thread(target=_exit_when_parent_dies, daemon=True).start()

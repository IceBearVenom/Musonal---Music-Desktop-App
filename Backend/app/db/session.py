from pathlib import Path

import sqlalchemy.dialects.sqlite  # noqa: F401 - ensures PyInstaller bundles the SQLite dialect
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import DB_PATH


class Base(DeclarativeBase):
    pass


def make_engine(db_path: Path = DB_PATH) -> Engine:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    eng = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(eng, "connect")
    def _set_sqlite_pragmas(dbapi_conn, _connection_record) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

    return eng


engine = make_engine(DB_PATH)
SessionLocal = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)


def init_db(target_engine: Engine | None = None) -> None:
    # Ensure ORM models are imported and registered on Base.metadata before create_all.
    import app.db.models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)

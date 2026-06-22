from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import ROOT_DIR, settings


class Base(DeclarativeBase):
    pass


def _normalize_sqlite_url(url: str) -> str:
    if not url.startswith("sqlite:///"):
        return url
    db_path = url.removeprefix("sqlite:///")
    path = Path(db_path)
    if not path.is_absolute():
        path = ROOT_DIR / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{path.as_posix()}"


engine = create_engine(
    _normalize_sqlite_url(settings.database.url),
    connect_args={"check_same_thread": False},
    future=True,
)


@event.listens_for(engine, "connect")
def configure_sqlite(connection, _connection_record) -> None:
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_database() -> None:
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _ensure_runtime_columns()


def _ensure_runtime_columns() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("ratings"):
        return
    columns = {column["name"] for column in inspector.get_columns("ratings")}
    statements = []
    if "tag_fit" not in columns:
        statements.append("ALTER TABLE ratings ADD COLUMN tag_fit VARCHAR(30)")
    if "tag_fit_comment" not in columns:
        statements.append("ALTER TABLE ratings ADD COLUMN tag_fit_comment TEXT")
    if not statements:
        return
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def check_database() -> bool:
    with Session(engine) as session:
        session.execute(text("SELECT 1"))
    return True

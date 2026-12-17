"""Database engine, session management, and readiness checks."""

from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def ensure_sqlite_directory(database_url: str) -> None:
    """Ensure the parent directory exists for file-backed SQLite databases."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return

    db_path = url.database
    if db_path and db_path != ":memory:":
        Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)


def _configure_sqlite_foreign_keys(db_engine: Engine) -> None:
    """Enable SQLite PRAGMA foreign_keys=ON on every DBAPI connection."""

    @event.listens_for(db_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()


def create_db_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy engine for SQLite or PostgreSQL."""
    url = make_url(database_url)
    backend = url.get_backend_name()

    if backend == "sqlite":
        ensure_sqlite_directory(database_url)
        db_engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False, "timeout": 15},
            pool_pre_ping=True,
        )
        _configure_sqlite_foreign_keys(db_engine)
        return db_engine

    return create_engine(
        database_url,
        pool_pre_ping=True,
    )


_settings = get_settings()
engine: Engine = create_db_engine(_settings.DATABASE_URL)

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session with automatic rollback on errors."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_database_connection(db_engine: Engine | None = None) -> bool:
    """Verify database connectivity via a lightweight SELECT 1 query."""
    target_engine = db_engine or engine
    try:
        with target_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as exc:
        logger.error("Database connectivity check failed: %s", type(exc).__name__)
        return False
    except Exception as exc:
        logger.error("Unexpected database check failure: %s", type(exc).__name__)
        return False


def init_db(db_engine: Engine | None = None) -> None:
    """Prepare database runtime prerequisites without bypassing Alembic migrations."""
    target_engine = db_engine or engine
    ensure_sqlite_directory(str(target_engine.url))
    if not check_database_connection(target_engine):
        logger.warning("Database is not reachable during startup initialization.")

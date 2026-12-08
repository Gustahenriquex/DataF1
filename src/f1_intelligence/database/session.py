"""PostgreSQL connection management and health checks."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import TYPE_CHECKING

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from f1_intelligence.exceptions import DatabaseUnavailableError

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy import Connection

    from f1_intelligence.config.settings import Settings

logger = logging.getLogger(__name__)
RAW_SCHEMA = "raw"


def get_engine(settings: Settings, *, connect_timeout_s: int | None = None) -> Engine:
    """Create a SQLAlchemy engine configured from `Settings`."""
    connect_args: dict[str, object] = {}
    if connect_timeout_s is not None:
        connect_args["connect_timeout"] = connect_timeout_s
    return create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args)


class DatabaseManager:
    """Manages SQLAlchemy Engine lifecycle and connection/health checks."""

    def __init__(self, engine: Engine, *, schema_prefix: str = "marts.") -> None:
        self._engine = engine
        self._schema_prefix = schema_prefix

    @classmethod
    def from_settings(cls, settings: Settings, *, connect_timeout_s: int = 5) -> DatabaseManager:
        """Instantiate a manager bound to PostgreSQL from application settings."""
        if not settings.db_password.get_secret_value():
            raise DatabaseUnavailableError("F1I_DB_PASSWORD is not configured.")
        engine = get_engine(settings, connect_timeout_s=connect_timeout_s)
        return cls(engine, schema_prefix="marts.")

    @property
    def engine(self) -> Engine:
        """Underlying SQLAlchemy engine."""
        return self._engine

    @property
    def schema_prefix(self) -> str:
        """Schema prefix for mart relations (empty string in SQLite test environments)."""
        return self._schema_prefix

    def table(self, name: str) -> str:
        """Return qualified table name (e.g. `marts.mart_laps` or `mart_laps`)."""
        return f"{self._schema_prefix}{name}"

    @contextmanager
    def connect(self) -> Iterator[Connection]:
        """Open a SQLAlchemy connection, wrapping driver errors in `DatabaseUnavailableError`."""
        try:
            with self._engine.connect() as conn:
                yield conn
        except SQLAlchemyError as exc:
            logger.warning("database connection/query failed", extra={"error": str(exc)[:200]})
            raise DatabaseUnavailableError(
                f"Warehouse unavailable: {str(exc).splitlines()[0]}"
            ) from exc

    def ping(self) -> tuple[bool, str]:
        """Return `(ok, detail)` without raising on connectivity failures."""
        try:
            with self._engine.connect() as conn:
                dialect = self._engine.dialect.name
                if dialect == "postgresql":
                    version = conn.execute(text("SHOW server_version")).scalar_one()
                    return True, f"PostgreSQL {version}"
                conn.execute(text("SELECT 1"))
                return True, f"{dialect} ready"
        except Exception as exc:
            return False, str(exc).splitlines()[0][:160]

    def dispose(self) -> None:
        """Dispose pooled database connections."""
        self._engine.dispose()

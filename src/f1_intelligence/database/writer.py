"""PostgreSQL raw schema writer, idempotent partition replacement, and run manifest."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import pandas as pd
from sqlalchemy import Engine, inspect, text

from f1_intelligence.database.session import RAW_SCHEMA

logger = logging.getLogger(__name__)

_INGESTION_RUNS_DDL = f"""
CREATE TABLE IF NOT EXISTS "{RAW_SCHEMA}"."ingestion_runs" (
    run_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    season INTEGER,
    event TEXT,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    status TEXT NOT NULL,
    records_processed INTEGER NOT NULL DEFAULT 0,
    records_rejected INTEGER NOT NULL DEFAULT 0,
    error_message TEXT
)
"""


def ensure_ingestion_runs_table(engine: Engine) -> None:
    """Create `raw.ingestion_runs` if it does not yet exist."""
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{RAW_SCHEMA}"'))
            conn.execute(text(_INGESTION_RUNS_DDL))
        else:
            conn.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS ingestion_runs (
                        run_id TEXT PRIMARY KEY,
                        source TEXT NOT NULL,
                        season INTEGER,
                        event TEXT,
                        started_at TEXT NOT NULL,
                        finished_at TEXT,
                        status TEXT NOT NULL,
                        records_processed INTEGER NOT NULL DEFAULT 0,
                        records_rejected INTEGER NOT NULL DEFAULT 0,
                        error_message TEXT
                    )
                    """
                )
            )


def record_ingestion_run(
    engine: Engine,
    *,
    source: str,
    season: int | None,
    event: str | None,
    status: str,
    records_processed: int = 0,
    records_rejected: int = 0,
    error_message: str | None = None,
    started_at: datetime | None = None,
    finished_at: datetime | None = None,
    run_id: str | None = None,
) -> str:
    """Insert an execution metadata row into `raw.ingestion_runs` and return `run_id`."""
    ensure_ingestion_runs_table(engine)
    rid = run_id or uuid4().hex
    now = datetime.now(UTC)
    started = started_at or now
    finished = finished_at or now
    table_ref = (
        f'"{RAW_SCHEMA}"."ingestion_runs"'
        if engine.dialect.name == "postgresql"
        else "ingestion_runs"
    )
    with engine.begin() as conn:
        conn.execute(
            text(
                f"""
                INSERT INTO {table_ref} (
                    run_id, source, season, event, started_at, finished_at,
                    status, records_processed, records_rejected, error_message
                ) VALUES (
                    :run_id, :source, :season, :event, :started_at, :finished_at,
                    :status, :records_processed, :records_rejected, :error_message
                )
                """
            ),
            {
                "run_id": rid,
                "source": source,
                "season": season,
                "event": event,
                "started_at": started.isoformat()
                if engine.dialect.name != "postgresql"
                else started,
                "finished_at": finished.isoformat()
                if engine.dialect.name != "postgresql"
                else finished,
                "status": status,
                "records_processed": records_processed,
                "records_rejected": records_rejected,
                "error_message": error_message[:1000] if error_message else None,
            },
        )
    return rid


def replace_partition(
    engine: Engine, df: pd.DataFrame, table: str, keys: Sequence[str], schema: str = RAW_SCHEMA
) -> int:
    """Delete rows matching `df`'s key values, then insert `df`, in a single transaction."""
    if df.empty:
        logger.warning("nothing to load", extra={"table": table})
        return 0
    is_pg = engine.dialect.name == "postgresql"
    target_schema = schema if is_pg else None
    qualified = f'"{schema}"."{table}"' if is_pg else f'"{table}"'
    with engine.begin() as conn:
        if is_pg:
            conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
        if inspect(conn).has_table(table, schema=target_schema):
            where = " AND ".join(f'"{k}" = :{k}' for k in keys)
            for values in df[list(keys)].drop_duplicates().to_dict("records"):
                conn.execute(text(f"DELETE FROM {qualified} WHERE {where}"), values)
        df.to_sql(
            table, conn, schema=target_schema, if_exists="append", index=False, chunksize=2000
        )
    logger.info("loaded", extra={"table": f"{schema}.{table}", "rows": len(df)})
    return len(df)

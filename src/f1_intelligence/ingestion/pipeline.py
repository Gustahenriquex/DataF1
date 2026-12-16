"""End-to-end steps behind the CLI: ingest (sources -> raw files -> raw schema) and build (dbt)."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from uuid import uuid4

import pandas as pd

from f1_intelligence.config.settings import PROJECT_ROOT, Settings
from f1_intelligence.data.contracts import (
    validate_laps,
    validate_results,
    validate_standings,
    validate_stints,
)
from f1_intelligence.data.laps import derive_stints, flag_clean_laps
from f1_intelligence.database.session import get_engine
from f1_intelligence.database.writer import record_ingestion_run, replace_partition
from f1_intelligence.ingestion.fastf1_loader import load_race_laps
from f1_intelligence.ingestion.jolpica import (
    JolpicaClient,
    constructor_standings_frame,
    driver_standings_frame,
    results_frame,
)

logger = logging.getLogger(__name__)
DBT_DIR = PROJECT_ROOT / "dbt"

# FastF1 allows 500 calls/h (a full race load uses roughly 20). When the budget runs out we
# wait for the sliding window to free up instead of failing the remaining rounds.
RATE_LIMIT_WAIT_S = 15 * 60
MAX_RATE_LIMIT_WAITS = 8  # up to 2 h per round


def _is_rate_limited(exc: Exception) -> bool:
    message = str(exc)
    return type(exc).__name__ == "RateLimitExceededError" or "calls/h" in message


@dataclass
class IngestReport:
    """Summary of loaded and failed rounds for an ingestion run."""

    loaded_rounds: list[int] = field(default_factory=list)
    failed_rounds: dict[int, str] = field(default_factory=dict)


def parse_rounds(spec: str | None, available: list[int]) -> list[int]:
    """'1-3,7' -> [1, 2, 3, 7]; None -> every available round."""
    if not spec:
        return sorted(available)
    rounds: set[int] = set()
    for part in spec.split(","):
        start, _, end = part.strip().partition("-")
        rounds.update(range(int(start), int(end or start) + 1))
    return sorted(rounds)


def ingest_season(
    settings: Settings, season: int, rounds_spec: str | None = None, refresh: bool = False
) -> IngestReport:
    """Ingest Jolpica season standings/results and FastF1 race laps into PostgreSQL `raw`."""
    engine = get_engine(settings)
    jolpica = JolpicaClient(settings)
    fresh = refresh or season >= date.today().year

    jolpica_started = datetime.now(UTC)
    try:
        raw_results = results_frame(jolpica.fetch(f"{season}/results", refresh=fresh))
        raw_standings = driver_standings_frame(
            jolpica.fetch(f"{season}/driverStandings", refresh=fresh)
        )
        c_standings = constructor_standings_frame(
            jolpica.fetch(f"{season}/constructorStandings", refresh=fresh)
        )
        res_out = validate_results(raw_results)
        std_out = validate_standings(raw_standings)
        results = res_out.frame.assign(data_source="jolpica", ingested_at=jolpica_started)
        standings = std_out.frame.assign(data_source="jolpica", ingested_at=jolpica_started)
        rows = replace_partition(engine, results, "jolpica_results", keys=["season"])
        rows += replace_partition(engine, standings, "jolpica_driver_standings", keys=["season"])
        if not c_standings.empty:
            c_df = c_standings.assign(data_source="jolpica", ingested_at=jolpica_started)
            rows += replace_partition(
                engine, c_df, "jolpica_constructor_standings", keys=["season"]
            )
        record_ingestion_run(
            engine,
            run_id=uuid4().hex,
            source="jolpica",
            season=season,
            event="season_summary",
            started_at=jolpica_started,
            finished_at=datetime.now(UTC),
            status="success",
            records_processed=rows,
            records_rejected=res_out.records_rejected + std_out.records_rejected,
        )
    except Exception as exc:
        record_ingestion_run(
            engine,
            run_id=uuid4().hex,
            source="jolpica",
            season=season,
            event="season_summary",
            started_at=jolpica_started,
            finished_at=datetime.now(UTC),
            status="failed",
            error_message=str(exc),
        )
        raise

    report = IngestReport()
    available_rounds = results["round"].unique().tolist() if not results.empty else []
    for round_ in parse_rounds(rounds_spec, available_rounds):
        round_started = datetime.now(UTC)
        try:
            raw_laps = _with_rate_limit_waits(
                lambda r=round_: _race_laps(settings, season, r, refresh)
            )
            laps_out = validate_laps(flag_clean_laps(raw_laps))
            stints_out = validate_stints(derive_stints(laps_out.frame))
            laps = laps_out.frame.assign(data_source="fastf1", ingested_at=round_started)
            stints = stints_out.frame.assign(data_source="fastf1", ingested_at=round_started)
            processed = replace_partition(engine, laps, "fastf1_laps", keys=["season", "round"])
            processed += replace_partition(
                engine, stints, "fastf1_stints", keys=["season", "round"]
            )
            rejected = laps_out.records_rejected + stints_out.records_rejected
            report.loaded_rounds.append(round_)
            record_ingestion_run(
                engine,
                run_id=uuid4().hex,
                source="fastf1",
                season=season,
                event=f"round_{round_:02d}",
                started_at=round_started,
                finished_at=datetime.now(UTC),
                status="success",
                records_processed=processed,
                records_rejected=rejected,
            )
        except Exception as exc:  # one bad session must not stop the season
            logger.exception("round failed", extra={"season": season, "round": round_})
            reason = str(exc).splitlines()[0][:200]
            report.failed_rounds[round_] = reason
            record_ingestion_run(
                engine,
                run_id=uuid4().hex,
                source="fastf1",
                season=season,
                event=f"round_{round_:02d}",
                started_at=round_started,
                finished_at=datetime.now(UTC),
                status="failed",
                error_message=reason,
            )
    return report


def _with_rate_limit_waits(
    load: Callable[[], pd.DataFrame],
    sleep: Callable[[float], None] = time.sleep,
    wait_s: float = RATE_LIMIT_WAIT_S,
    max_waits: int = MAX_RATE_LIMIT_WAITS,
) -> pd.DataFrame:
    for attempt in range(max_waits + 1):
        try:
            return load()
        except Exception as exc:
            if attempt == max_waits or not _is_rate_limited(exc):
                raise
            logger.warning(
                "rate limited, waiting", extra={"wait_s": wait_s, "attempt": attempt + 1}
            )
            sleep(wait_s)
    raise AssertionError("unreachable")


def _race_laps(settings: Settings, season: int, round_: int, refresh: bool) -> pd.DataFrame:
    path = settings.raw_dir / "fastf1" / str(season) / f"{round_:02d}_R_laps.parquet"
    if path.exists() and not refresh:
        return pd.read_parquet(path)
    laps = load_race_laps(season, round_, settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    laps.to_parquet(path, index=False)
    return laps


def cleanup_stale_dbt_backups(settings: Settings) -> int:
    """Drop leftover `*__dbt_backup` views/tables from interrupted dbt runs."""
    from sqlalchemy import text

    engine = get_engine(settings)
    dropped = 0
    try:
        with engine.begin() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT table_schema, table_name, table_type
                    FROM information_schema.tables
                    WHERE table_schema IN ('staging', 'intermediate', 'marts', 'analytics')
                      AND table_name LIKE '%\\_\\_dbt\\_backup' ESCAPE '\\'
                    """
                )
            ).fetchall()
            for schema, name, table_type in rows:
                kind = "VIEW" if "VIEW" in str(table_type).upper() else "TABLE"
                conn.execute(text(f'DROP {kind} IF EXISTS "{schema}"."{name}" CASCADE'))
                dropped += 1
    except Exception as exc:
        logger.debug("skipped stale dbt backup cleanup", extra={"reason": str(exc)[:120]})
    finally:
        engine.dispose()
    return dropped


def run_dbt(settings: Settings, args: list[str]) -> bool:
    """Run dbt in-process, passing DB credentials temporarily via environment variables."""
    from dbt.cli.main import dbtRunner

    if args and args[0] in {"build", "run"}:
        cleanup_stale_dbt_backups(settings)

    env_overrides = {
        "F1I_DB_HOST": settings.db_host,
        "F1I_DB_PORT": str(settings.db_port),
        "F1I_DB_NAME": settings.db_name,
        "F1I_DB_USER": settings.db_user,
        "F1I_DB_PASSWORD": settings.db_password.get_secret_value(),
    }
    previous = {k: os.environ.get(k) for k in env_overrides}
    os.environ.update(env_overrides)
    try:
        result = dbtRunner().invoke(
            [*args, "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
        )
        return result.success
    finally:
        for key, old_val in previous.items():
            if old_val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old_val

"""Warehouse repository reading dbt `marts` relations without Streamlit coupling."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from f1_intelligence.database.session import DatabaseManager
from f1_intelligence.exceptions import DatabaseUnavailableError

logger = logging.getLogger(__name__)


class WarehouseRepository:
    """Typed read repository over the `marts` warehouse tables."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def query_df(self, sql: str, **params: Any) -> pd.DataFrame:
        """Execute a parameterized SQL query and return a DataFrame."""
        try:
            with self._db.connect() as conn:
                return pd.read_sql(text(sql), conn, params=params)
        except DatabaseUnavailableError:
            raise
        except SQLAlchemyError as exc:
            raise DatabaseUnavailableError(
                f"Warehouse query failed: {str(exc).splitlines()[0]}"
            ) from exc

    def _relation_exists(self, table_name: str) -> bool:
        """Check whether a mart table exists (safe across PostgreSQL & SQLite)."""
        dialect = self._db.engine.dialect.name
        try:
            with self._db.connect() as conn:
                if dialect == "postgresql":
                    schema, _, tbl = self._db.table(table_name).rpartition(".")
                    res = conn.execute(
                        text(
                            "SELECT 1 FROM information_schema.tables "
                            "WHERE table_schema = :schema AND table_name = :tbl LIMIT 1"
                        ),
                        {"schema": schema or "public", "tbl": tbl},
                    ).first()
                    return res is not None
                res = conn.execute(
                    text(
                        "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name = :tbl"
                    ),
                    {"tbl": table_name},
                ).first()
                return res is not None
        except DatabaseUnavailableError:
            return False

    def list_seasons(self) -> list[int]:
        """Return available seasons descending."""
        tbl = self._db.table("mart_race_results")
        df = self.query_df(f"SELECT DISTINCT season FROM {tbl} ORDER BY season DESC")
        return [int(v) for v in df["season"].tolist()]

    def list_races(self, season: int | None = None) -> pd.DataFrame:
        """Return distinct races, annotated with `has_lap_data`."""
        results_tbl = self._db.table("mart_race_results")
        laps_tbl = self._db.table("mart_laps")
        where = "WHERE r.season = :season" if season is not None else ""
        params: dict[str, Any] = {"season": season} if season is not None else {}
        sql = f"""
            SELECT DISTINCT
                r.season,
                r.round,
                r.race_name,
                r.race_date,
                r.circuit_id,
                r.circuit_name,
                r.country,
                CASE WHEN l.round IS NOT NULL THEN 1 ELSE 0 END AS has_lap_data
            FROM {results_tbl} r
            LEFT JOIN (
                SELECT DISTINCT season, round FROM {laps_tbl}
            ) l ON l.season = r.season AND l.round = r.round
            {where}
            ORDER BY r.season DESC, r.round ASC
        """
        df = self.query_df(sql, **params)
        if not df.empty:
            df["has_lap_data"] = df["has_lap_data"].astype(bool)
        return df

    def get_race_results(
        self, *, season: int | None = None, round_: int | None = None
    ) -> pd.DataFrame:
        """Return classified race results filtered by season and/or round."""
        tbl = self._db.table("mart_race_results")
        clauses, params = [], {}
        if season is not None:
            clauses.append("season = :season")
            params["season"] = season
        if round_ is not None:
            clauses.append("round = :round")
            params["round"] = round_
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return self.query_df(
            f"SELECT * FROM {tbl} {where} ORDER BY season, round, position", **params
        )

    def get_driver_standings(self, season: int) -> pd.DataFrame:
        """Return latest driver standings snapshot for a season."""
        tbl = self._db.table("mart_driver_standings")
        return self.query_df(
            f"SELECT * FROM {tbl} WHERE season = :season ORDER BY position ASC",
            season=season,
        )

    def get_constructor_standings(self, season: int) -> pd.DataFrame:
        """Return constructor standings for a season (mart or derived from results)."""
        if self._relation_exists("mart_constructor_standings"):
            tbl = self._db.table("mart_constructor_standings")
            return self.query_df(
                f"SELECT * FROM {tbl} WHERE season = :season ORDER BY position ASC",
                season=season,
            )
        results_tbl = self._db.table("mart_race_results")
        return self.query_df(
            f"""
            SELECT
                season,
                MAX(round) AS after_round,
                ROW_NUMBER() OVER (
                    ORDER BY SUM(points) DESC,
                             SUM(CASE WHEN position = 1 THEN 1 ELSE 0 END) DESC
                ) AS position,
                constructor_id,
                constructor_name,
                SUM(points) AS points,
                SUM(CASE WHEN position = 1 THEN 1 ELSE 0 END) AS wins
            FROM {results_tbl}
            WHERE season = :season
            GROUP BY season, constructor_id, constructor_name
            ORDER BY points DESC, wins DESC
            """,
            season=season,
        )

    def get_championship_progression(self, season: int) -> pd.DataFrame:
        """Return cumulative driver & constructor points after each round."""
        if self._relation_exists("mart_championship_progression"):
            tbl = self._db.table("mart_championship_progression")
            return self.query_df(
                f"SELECT * FROM {tbl} WHERE season = :season "
                "ORDER BY round, cumulative_points DESC",
                season=season,
            )
        results_tbl = self._db.table("mart_race_results")
        return self.query_df(
            f"""
            WITH driver_rounds AS (
                SELECT
                    season, round, race_name,
                    'driver' AS entity_type,
                    driver_id AS entity_id,
                    driver_name AS entity_name,
                    constructor_name AS team_name,
                    SUM(points) AS round_points,
                    SUM(CASE WHEN position = 1 THEN 1 ELSE 0 END) AS round_wins
                FROM {results_tbl}
                WHERE season = :season
                GROUP BY season, round, race_name, driver_id, driver_name, constructor_name
            ),
            constructor_rounds AS (
                SELECT
                    season, round, race_name,
                    'constructor' AS entity_type,
                    constructor_id AS entity_id,
                    constructor_name AS entity_name,
                    constructor_name AS team_name,
                    SUM(points) AS round_points,
                    SUM(CASE WHEN position = 1 THEN 1 ELSE 0 END) AS round_wins
                FROM {results_tbl}
                WHERE season = :season
                GROUP BY season, round, race_name, constructor_id, constructor_name
            ),
            combined AS (
                SELECT * FROM driver_rounds
                UNION ALL
                SELECT * FROM constructor_rounds
            )
            SELECT
                season, round, race_name, entity_type, entity_id, entity_name, team_name,
                round_points,
                SUM(round_points) OVER (
                    PARTITION BY season, entity_type, entity_id ORDER BY round
                ) AS cumulative_points,
                SUM(round_wins) OVER (
                    PARTITION BY season, entity_type, entity_id ORDER BY round
                ) AS wins_to_date
            FROM combined
            ORDER BY entity_type, round, cumulative_points DESC
            """,
            season=season,
        )

    def get_laps(
        self,
        *,
        season: int,
        round_: int,
        drivers: list[str] | None = None,
        clean_only: bool = False,
    ) -> pd.DataFrame:
        """Return laps for a race session with optional driver and clean-lap filtering."""
        tbl = self._db.table("mart_laps")
        clauses = ["season = :season", "round = :round"]
        params: dict[str, Any] = {"season": season, "round": round_}
        if clean_only:
            clauses.append("is_clean = TRUE")
        df = self.query_df(
            f"SELECT * FROM {tbl} WHERE {' AND '.join(clauses)} ORDER BY driver, lap_number",
            **params,
        )
        if drivers:
            upper = {d.upper() for d in drivers}
            df = df[df["driver"].astype(str).str.upper().isin(upper)].copy()
        return df

    def get_stints(self, *, season: int, round_: int) -> pd.DataFrame:
        """Return stint summaries for a race session."""
        tbl = self._db.table("mart_stints")
        return self.query_df(
            f"SELECT * FROM {tbl} WHERE season = :season AND round = :round ORDER BY driver, stint",
            season=season,
            round=round_,
        )

    def get_race_pace(self, *, season: int, round_: int) -> pd.DataFrame:
        """Return per-driver clean-lap race pace summary for a race."""
        tbl = self._db.table("mart_race_pace")
        return self.query_df(
            f"SELECT * FROM {tbl} WHERE season = :season AND round = :round "
            "ORDER BY median_lap_s ASC",
            season=season,
            round=round_,
        )

    def get_pit_stops(self, *, season: int, round_: int) -> pd.DataFrame:
        """Return pit stop events if `mart_pit_stops` exists, else derive empty frame."""
        if self._relation_exists("mart_pit_stops"):
            tbl = self._db.table("mart_pit_stops")
            return self.query_df(
                f"SELECT * FROM {tbl} WHERE season = :season AND round = :round "
                "ORDER BY pit_lap, driver",
                season=season,
                round=round_,
            )
        return pd.DataFrame()

    def get_data_coverage(self, *, season: int | None = None) -> pd.DataFrame:
        """Return per-race data coverage and quality diagnostics."""
        tbl = self._db.table("mart_data_coverage")
        if season is not None:
            return self.query_df(
                f"SELECT * FROM {tbl} WHERE season = :season ORDER BY season, round",
                season=season,
            )
        return self.query_df(f"SELECT * FROM {tbl} ORDER BY season, round")

    def list_drivers(self, *, season: int | None = None) -> pd.DataFrame:
        """Return distinct drivers from race results."""
        tbl = self._db.table("mart_race_results")
        where = "WHERE season = :season" if season is not None else ""
        params = {"season": season} if season is not None else {}
        return self.query_df(
            f"""
            SELECT DISTINCT driver_id, driver_code, driver_name,
                   MAX(constructor_name) AS constructor_name
            FROM {tbl}
            {where}
            GROUP BY driver_id, driver_code, driver_name
            ORDER BY driver_name
            """,
            **params,
        )

    def list_teams(self, *, season: int | None = None) -> pd.DataFrame:
        """Return distinct constructors from race results."""
        tbl = self._db.table("mart_race_results")
        where = "WHERE season = :season" if season is not None else ""
        params = {"season": season} if season is not None else {}
        return self.query_df(
            f"""
            SELECT DISTINCT constructor_id, constructor_name
            FROM {tbl}
            {where}
            ORDER BY constructor_name
            """,
            **params,
        )

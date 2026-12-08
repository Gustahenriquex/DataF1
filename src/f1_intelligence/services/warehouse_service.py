"""Framework-agnostic analytical & warehouse query service."""

from __future__ import annotations

from typing import Any

import pandas as pd

from f1_intelligence.config.settings import Settings
from f1_intelligence.database.repositories import WarehouseRepository
from f1_intelligence.database.session import DatabaseManager
from f1_intelligence.exceptions import DataNotFoundError
from f1_intelligence.schemas import (
    AvailabilityInfo,
    ChampionshipPointRow,
    ConstructorStandingRow,
    DataCoverageRow,
    DriverPaceRow,
    DriverStandingRow,
    DriverSummary,
    PitStopRow,
    RaceResultRow,
    RaceSummary,
    StintRow,
    TeamSummary,
)


class WarehouseService:
    """High-level read & availability service shared by UI, API, and AI tools."""

    def __init__(self, repo: WarehouseRepository, settings: Settings | None = None) -> None:
        self._repo = repo
        self._settings = settings

    @classmethod
    def from_settings(cls, settings: Settings) -> WarehouseService:
        """Construct a `WarehouseService` connected to the configured PostgreSQL warehouse."""
        db = DatabaseManager.from_settings(settings)
        return cls(WarehouseRepository(db), settings=settings)

    @property
    def repository(self) -> WarehouseRepository:
        """Expose underlying repository for analytical computations."""
        return self._repo

    def list_seasons(self) -> list[int]:
        """Return available seasons in descending order."""
        return self._repo.list_seasons()

    def list_races(self, season: int | None = None) -> list[RaceSummary]:
        """Return race calendar entries with lap-data availability flags."""
        df = self._repo.list_races(season=season)
        return [RaceSummary(**row) for row in df.to_dict("records")]

    def list_drivers(self, season: int | None = None) -> list[DriverSummary]:
        """Return drivers present in race results."""
        df = self._repo.list_drivers(season=season)
        return [DriverSummary(**row) for row in df.to_dict("records")]

    def list_teams(self, season: int | None = None) -> list[TeamSummary]:
        """Return constructors present in race results."""
        df = self._repo.list_teams(season=season)
        return [TeamSummary(**row) for row in df.to_dict("records")]

    def get_race_results(self, season: int, round_: int | None = None) -> list[RaceResultRow]:
        """Return classified race results for a season or specific round."""
        df = self._repo.get_race_results(season=season, round_=round_)
        if df.empty:
            raise DataNotFoundError(f"No race results found for season={season}, round={round_}.")
        return [RaceResultRow(**row) for row in df.to_dict("records")]

    def get_driver_standings(self, season: int) -> list[DriverStandingRow]:
        """Return driver standings snapshot for a season."""
        df = self._repo.get_driver_standings(season)
        return [DriverStandingRow(**row) for row in df.to_dict("records")]

    def get_constructor_standings(self, season: int) -> list[ConstructorStandingRow]:
        """Return constructor standings for a season."""
        df = self._repo.get_constructor_standings(season)
        return [ConstructorStandingRow(**row) for row in df.to_dict("records")]

    def get_championship_progression(self, season: int) -> list[ChampionshipPointRow]:
        """Return cumulative driver & constructor points progression by round."""
        df = self._repo.get_championship_progression(season)
        return [ChampionshipPointRow(**row) for row in df.to_dict("records")]

    def get_laps_frame(
        self,
        *,
        season: int,
        round_: int,
        drivers: list[str] | None = None,
        clean_only: bool = False,
    ) -> pd.DataFrame:
        """Return raw/mart laps DataFrame for analytical computation and visualization."""
        return self._repo.get_laps(
            season=season, round_=round_, drivers=drivers, clean_only=clean_only
        )

    def get_stints(self, *, season: int, round_: int) -> list[StintRow]:
        """Return stint summaries for a race."""
        df = self._repo.get_stints(season=season, round_=round_)
        return [StintRow(**row) for row in df.to_dict("records")]

    def get_race_pace(self, *, season: int, round_: int) -> list[DriverPaceRow]:
        """Return per-driver clean-lap race pace metrics."""
        df = self._repo.get_race_pace(season=season, round_=round_)
        return [DriverPaceRow(**row) for row in df.to_dict("records")]

    def get_pit_stops(self, *, season: int, round_: int) -> list[PitStopRow]:
        """Return pit stop events for a race if available."""
        df = self._repo.get_pit_stops(season=season, round_=round_)
        if df.empty:
            return []
        return [PitStopRow(**row) for row in df.to_dict("records")]

    def get_data_coverage(self, *, season: int | None = None) -> list[DataCoverageRow]:
        """Return per-race data coverage metrics."""
        df = self._repo.get_data_coverage(season=season)
        return [DataCoverageRow(**row) for row in df.to_dict("records")]

    def check_lap_availability(self, *, season: int, round_: int) -> AvailabilityInfo:
        """Return explicit availability status for FastF1 lap timing of a race."""
        df = self._repo.get_laps(season=season, round_=round_)
        available = not df.empty
        notes = (
            None
            if available
            else "No FastF1 lap timing found in warehouse (pre-2018 or not yet ingested)."
        )
        return AvailabilityInfo(
            available=available,
            source="marts.mart_laps",
            season=season,
            round=round_,
            record_count=len(df),
            notes=notes,
        )

    def get_season_overview_summary(self, season: int) -> dict[str, Any]:
        """Return aggregated season overview metrics (races, wins, podiums, standings)."""
        results_df = self._repo.get_race_results(season=season)
        driver_standings = self.get_driver_standings(season)
        constructor_standings = self.get_constructor_standings(season)
        progression = self.get_championship_progression(season)
        total_races = int(results_df["round"].nunique()) if not results_df.empty else 0
        winners = (
            results_df[results_df["position"] == 1].sort_values("round").to_dict("records")
            if not results_df.empty
            else []
        )
        podiums_by_driver: dict[str, int] = {}
        wins_by_driver: dict[str, int] = {}
        if not results_df.empty:
            podiums_by_driver = (
                results_df[results_df["position"] <= 3]
                .groupby("driver_name")
                .size()
                .sort_values(ascending=False)
                .to_dict()
            )
            wins_by_driver = (
                results_df[results_df["position"] == 1]
                .groupby("driver_name")
                .size()
                .sort_values(ascending=False)
                .to_dict()
            )
        return {
            "season": season,
            "total_races": total_races,
            "driver_standings": driver_standings,
            "constructor_standings": constructor_standings,
            "progression": progression,
            "winners": winners,
            "wins_by_driver": wins_by_driver,
            "podiums_by_driver": podiums_by_driver,
        }

"""Pydantic domain schemas shared across services, API routers, and AI tools."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DomainModel(BaseModel):
    """Base schema with strict attribute population and clean serialization."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class AvailabilityInfo(DomainModel):
    """Explicit data availability indicator surfaced to UI, API, and AI consumers."""

    available: bool
    source: str
    season: int | None = None
    round: int | None = None
    record_count: int = 0
    notes: str | None = None


class RaceSummary(DomainModel):
    """Race weekend metadata."""

    season: int
    round: int
    race_name: str
    race_date: date | None = None
    circuit_id: str | None = None
    circuit_name: str | None = None
    country: str | None = None
    has_lap_data: bool = False


class DriverSummary(DomainModel):
    """Driver reference record."""

    driver_id: str
    driver_code: str | None = None
    driver_name: str
    constructor_name: str | None = None


class TeamSummary(DomainModel):
    """Constructor/team reference record."""

    constructor_id: str
    constructor_name: str


class RaceResultRow(DomainModel):
    """Classified race result row."""

    season: int
    round: int
    race_name: str
    race_date: date | None = None
    circuit_id: str | None = None
    circuit_name: str | None = None
    country: str | None = None
    driver_id: str
    driver_code: str | None = None
    driver_name: str
    constructor_id: str
    constructor_name: str
    grid: int
    position: int
    position_text: str
    points: float
    laps: int
    status: str
    positions_gained: int | None = None


class DriverStandingRow(DomainModel):
    """Driver championship standing snapshot."""

    season: int
    after_round: int
    position: int | None = None
    driver_id: str
    driver_code: str | None = None
    driver_name: str
    constructor_name: str | None = None
    points: float
    wins: int


class ConstructorStandingRow(DomainModel):
    """Constructor championship standing summary."""

    season: int
    after_round: int
    position: int
    constructor_id: str
    constructor_name: str
    points: float
    wins: int


class ChampionshipPointRow(DomainModel):
    """Cumulative championship progression after each round."""

    season: int
    round: int
    race_name: str
    entity_type: str  # "driver" | "constructor"
    entity_id: str
    entity_name: str
    team_name: str | None = None
    round_points: float
    cumulative_points: float
    wins_to_date: int


class StintRow(DomainModel):
    """Driver stint summary."""

    season: int
    round: int
    driver: str
    team: str | None = None
    stint: int
    compound: str
    start_lap: int
    end_lap: int
    laps: int
    tyre_life_start: int | None = None
    fresh_tyre: bool | None = None
    clean_laps: int


class DriverPaceRow(DomainModel):
    """Clean-lap race pace summary for one driver in one race."""

    season: int
    round: int
    driver: str
    driver_name: str | None = None
    team: str | None = None
    finish_position: int | None = None
    clean_laps: int
    median_lap_s: float
    mean_lap_s: float
    std_lap_s: float | None = None
    iqr_lap_s: float
    gap_to_best_s: float


class PitStopRow(DomainModel):
    """Derived pit stop event with green/SC context."""

    season: int
    round: int
    driver: str
    team: str | None = None
    pit_lap: int
    stint_before: int | None = None
    stint_after: int | None = None
    compound_before: str | None = None
    compound_after: str | None = None
    pit_lane_loss_s: float | None = None
    track_status: str | None = None
    under_safety_car: bool = False


class DataCoverageRow(DomainModel):
    """Per-race data completeness and quality metrics."""

    season: int
    round: int
    event_name: str | None = None
    drivers: int
    laps: int
    laps_without_time: int
    pct_clean: float
    laps_unknown_compound: int
    laps_not_green: int


class IngestionRunRecord(DomainModel):
    """Execution metadata record for raw ingestion runs."""

    run_id: str
    source: str
    season: int | None = None
    event: str | None = None
    started_at: datetime
    finished_at: datetime | None = None
    status: str
    records_processed: int = 0
    records_rejected: int = 0
    error_message: str | None = None


class ErrorResponse(DomainModel):
    """Standardized API error payload."""

    error: str
    code: str
    detail: dict[str, Any] = Field(default_factory=dict)

"""Unit tests for DatabaseManager, WarehouseRepository, WarehouseService, and compound cleanup."""

from __future__ import annotations

import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from f1_intelligence.data.laps import derive_stints, flag_clean_laps, normalize_compound_series
from f1_intelligence.database import (
    DatabaseManager,
    WarehouseRepository,
    record_ingestion_run,
    replace_partition,
)
from f1_intelligence.exceptions import DatabaseUnavailableError, DataNotFoundError
from f1_intelligence.services import WarehouseService


def _seeded_service() -> WarehouseService:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    results = pd.DataFrame(
        [
            {
                "season": 2025,
                "round": 1,
                "race_name": "Australian Grand Prix",
                "race_date": "2025-03-16",
                "circuit_id": "albert_park",
                "circuit_name": "Albert Park Grand Prix Circuit",
                "country": "Australia",
                "driver_id": "norris",
                "driver_code": "NOR",
                "driver_name": "Lando Norris",
                "constructor_id": "mclaren",
                "constructor_name": "McLaren",
                "grid": 1,
                "position": 1,
                "position_text": "1",
                "points": 25.0,
                "laps": 57,
                "status": "Finished",
                "positions_gained": 0,
            },
            {
                "season": 2025,
                "round": 1,
                "race_name": "Australian Grand Prix",
                "race_date": "2025-03-16",
                "circuit_id": "albert_park",
                "circuit_name": "Albert Park Grand Prix Circuit",
                "country": "Australia",
                "driver_id": "max_verstappen",
                "driver_code": "VER",
                "driver_name": "Max Verstappen",
                "constructor_id": "red_bull",
                "constructor_name": "Red Bull",
                "grid": 3,
                "position": 2,
                "position_text": "2",
                "points": 18.0,
                "laps": 57,
                "status": "Finished",
                "positions_gained": 1,
            },
        ]
    )
    standings = pd.DataFrame(
        [
            {
                "season": 2025,
                "after_round": 1,
                "position": 1,
                "points": 25.0,
                "wins": 1,
                "driver_id": "norris",
                "driver_code": "NOR",
                "driver_name": "Lando Norris",
                "constructor_name": "McLaren",
            },
            {
                "season": 2025,
                "after_round": 1,
                "position": 2,
                "points": 18.0,
                "wins": 0,
                "driver_id": "max_verstappen",
                "driver_code": "VER",
                "driver_name": "Max Verstappen",
                "constructor_name": "Red Bull",
            },
        ]
    )
    laps = pd.DataFrame(
        [
            {
                "season": 2025,
                "round": 1,
                "event_name": "Australian Grand Prix",
                "driver": "NOR",
                "team": "McLaren",
                "lap_number": lap,
                "lap_time_s": 81.0 + 0.08 * lap,
                "sector1_s": 27.0,
                "sector2_s": 27.0,
                "sector3_s": 27.0 + 0.08 * lap,
                "stint": 1,
                "compound": "MEDIUM",
                "tyre_life": lap,
                "fresh_tyre": True,
                "is_in_lap": False,
                "is_out_lap": False,
                "track_status": "1",
                "position": 1,
                "deleted": False,
                "is_accurate": True,
                "is_clean": lap > 1,
                "driver_name": "Lando Norris",
            }
            for lap in range(1, 6)
        ]
        + [
            {
                "season": 2025,
                "round": 1,
                "event_name": "Australian Grand Prix",
                "driver": "VER",
                "team": "Red Bull",
                "lap_number": lap,
                "lap_time_s": 81.3 + 0.09 * lap,
                "sector1_s": 27.1,
                "sector2_s": 27.1,
                "sector3_s": 27.1 + 0.09 * lap,
                "stint": 1,
                "compound": "MEDIUM",
                "tyre_life": lap,
                "fresh_tyre": True,
                "is_in_lap": False,
                "is_out_lap": False,
                "track_status": "1",
                "position": 2,
                "deleted": False,
                "is_accurate": True,
                "is_clean": lap > 1,
                "driver_name": "Max Verstappen",
            }
            for lap in range(1, 6)
        ]
    )
    stints = pd.DataFrame(
        [
            {
                "season": 2025,
                "round": 1,
                "driver": "NOR",
                "team": "McLaren",
                "stint": 1,
                "compound": "MEDIUM",
                "start_lap": 1,
                "end_lap": 5,
                "laps": 5,
                "tyre_life_start": 1,
                "fresh_tyre": True,
                "clean_laps": 4,
            },
            {
                "season": 2025,
                "round": 1,
                "driver": "VER",
                "team": "Red Bull",
                "stint": 1,
                "compound": "MEDIUM",
                "start_lap": 1,
                "end_lap": 5,
                "laps": 5,
                "tyre_life_start": 1,
                "fresh_tyre": True,
                "clean_laps": 4,
            },
        ]
    )
    pace = pd.DataFrame(
        [
            {
                "season": 2025,
                "round": 1,
                "driver": "NOR",
                "team": "McLaren",
                "clean_laps": 4,
                "median_lap_s": 81.28,
                "mean_lap_s": 81.28,
                "std_lap_s": 0.1,
                "iqr_lap_s": 0.16,
                "gap_to_best_s": 0.0,
                "driver_name": "Lando Norris",
                "finish_position": 1,
            },
            {
                "season": 2025,
                "round": 1,
                "driver": "VER",
                "team": "Red Bull",
                "clean_laps": 4,
                "median_lap_s": 81.615,
                "mean_lap_s": 81.615,
                "std_lap_s": 0.11,
                "iqr_lap_s": 0.18,
                "gap_to_best_s": 0.335,
                "driver_name": "Max Verstappen",
                "finish_position": 2,
            },
        ]
    )
    coverage = pd.DataFrame(
        [
            {
                "season": 2025,
                "round": 1,
                "event_name": "Australian Grand Prix",
                "drivers": 2,
                "laps": 10,
                "laps_without_time": 0,
                "pct_clean": 80.0,
                "laps_unknown_compound": 0,
                "laps_not_green": 0,
            }
        ]
    )
    results.to_sql("mart_race_results", engine, index=False)
    standings.to_sql("mart_driver_standings", engine, index=False)
    laps.to_sql("mart_laps", engine, index=False)
    stints.to_sql("mart_stints", engine, index=False)
    pace.to_sql("mart_race_pace", engine, index=False)
    coverage.to_sql("mart_data_coverage", engine, index=False)

    db = DatabaseManager(engine, schema_prefix="")
    return WarehouseService(WarehouseRepository(db))


def test_warehouse_service_queries_all_core_entities() -> None:
    svc = _seeded_service()
    assert svc.list_seasons() == [2025]
    races = svc.list_races(season=2025)
    assert len(races) == 1
    assert races[0].has_lap_data is True

    overview = svc.get_season_overview_summary(2025)
    assert overview["total_races"] == 1
    assert overview["wins_by_driver"] == {"Lando Norris": 1}
    assert overview["constructor_standings"][0].constructor_name == "McLaren"
    assert len(overview["progression"]) == 4  # 2 drivers + 2 constructors

    pace = svc.get_race_pace(season=2025, round_=1)
    assert [p.driver for p in pace] == ["NOR", "VER"]
    assert svc.check_lap_availability(season=2025, round_=1).available is True


def test_warehouse_service_raises_data_not_found_for_missing_race() -> None:
    svc = _seeded_service()
    with pytest.raises(DataNotFoundError):
        svc.get_race_results(season=1999, round_=1)


def test_warehouse_service_wraps_missing_tables_as_database_unavailable() -> None:
    engine = create_engine("sqlite:///:memory:")
    svc = WarehouseService(WarehouseRepository(DatabaseManager(engine, schema_prefix="")))
    with pytest.raises(DatabaseUnavailableError):
        svc.list_seasons()


def test_normalize_compound_fixes_literal_none_and_empty_strings() -> None:
    raw = pd.Series(["SOFT", "None", None, "", " nan ", "HARD", "HYPER_TEST"])
    cleaned = normalize_compound_series(raw).tolist()
    assert cleaned == ["SOFT", "UNKNOWN", "UNKNOWN", "UNKNOWN", "UNKNOWN", "HARD", "UNKNOWN"]


def test_derive_stints_handles_literal_none_compound() -> None:
    df = pd.DataFrame(
        {
            "season": [2022, 2022],
            "round": [1, 1],
            "driver": ["VER", "VER"],
            "team": ["Red Bull", "Red Bull"],
            "lap_number": [2, 3],
            "lap_time_s": [90.1, 90.2],
            "pit_in_time_s": [None, None],
            "pit_out_time_s": [None, None],
            "track_status": ["1", "1"],
            "deleted": [False, False],
            "is_accurate": [True, True],
            "stint": [1, 1],
            "compound": ["None", "None"],
            "tyre_life": [1, 2],
            "fresh_tyre": [True, True],
        }
    )
    flagged = flag_clean_laps(df)
    stints = derive_stints(flagged)
    assert stints["compound"].tolist() == ["UNKNOWN"]


def test_replace_partition_and_ingestion_run_manifest_idempotent() -> None:
    engine = create_engine("sqlite:///:memory:")
    df = pd.DataFrame([{"season": 2025, "round": 1, "driver": "NOR"}])
    replace_partition(engine, df, "fastf1_laps", keys=["season", "round"])
    replace_partition(engine, df, "fastf1_laps", keys=["season", "round"])
    stored = pd.read_sql("SELECT * FROM fastf1_laps", engine)
    assert len(stored) == 1

    run_id = record_ingestion_run(
        engine,
        source="fastf1",
        season=2025,
        event="round_01",
        status="success",
        records_processed=1,
    )
    runs = pd.read_sql("SELECT * FROM ingestion_runs", engine)
    assert runs["run_id"].tolist() == [run_id]
    assert runs["status"].tolist() == ["success"]

"""Data quality and Pandera contract tests."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from f1_intelligence.config import PROJECT_ROOT
from f1_intelligence.data.contracts import (
    validate_laps,
    validate_results,
    validate_standings,
    validate_stints,
)
from f1_intelligence.data.laps import derive_stints, flag_clean_laps
from f1_intelligence.exceptions import DataValidationError


def test_validate_laps_rejects_non_positive_lap_times_and_cleans_compound() -> None:
    df = pd.DataFrame(
        {
            "season": [2022, 2022, 2022],
            "round": [1, 1, 1],
            "driver": ["VER", "VER", "VER"],
            "lap_number": [1, 2, 3],
            "lap_time_s": [92.0, -1.5, 91.2],
            "compound": ["None", "SOFT", ""],
            "tyre_life": [1.0, 2.0, 3.0],
        }
    )
    outcome = validate_laps(df)
    assert outcome.records_rejected == 1
    assert outcome.records_processed == 2
    assert outcome.frame["compound"].tolist() == ["UNKNOWN", "UNKNOWN"]


def test_validate_stints_enforces_lap_order() -> None:
    bad = pd.DataFrame(
        {
            "season": [2025],
            "round": [1],
            "driver": ["NOR"],
            "stint": [1],
            "compound": ["MEDIUM"],
            "start_lap": [10],
            "end_lap": [5],
            "laps": [1],
        }
    )
    with pytest.raises(DataValidationError):
        validate_stints(bad)


def test_validate_results_and_standings_happy_path() -> None:
    res = pd.DataFrame(
        [
            {
                "season": 2025,
                "round": 1,
                "race_name": "Australian Grand Prix",
                "race_date": "2025-03-16",
                "circuit_id": "albert_park",
                "driver_id": "norris",
                "driver_name": "Lando Norris",
                "constructor_id": "mclaren",
                "constructor_name": "McLaren",
                "grid": 1,
                "position": 1,
                "points": 25.0,
                "laps": 57,
                "status": "Finished",
            }
        ]
    )
    std = pd.DataFrame(
        [
            {
                "season": 2025,
                "after_round": 1,
                "points": 25.0,
                "wins": 1,
                "driver_id": "norris",
                "driver_name": "Lando Norris",
            }
        ]
    )
    assert validate_results(res).records_processed == 1
    assert validate_standings(std).records_processed == 1


@pytest.mark.parametrize(
    "parquet_path",
    [
        PROJECT_ROOT / "data" / "raw" / "fastf1" / "2022" / "01_R_laps.parquet",
        PROJECT_ROOT / "data" / "raw" / "fastf1" / "2025" / "01_R_laps.parquet",
    ],
)
def test_real_raw_parquet_passes_contracts_if_present(parquet_path: Path) -> None:
    if not parquet_path.exists():
        pytest.skip(f"Local raw file not present: {parquet_path}")
    df = flag_clean_laps(pd.read_parquet(parquet_path))
    laps_out = validate_laps(df)
    stints_out = validate_stints(derive_stints(laps_out.frame))
    assert laps_out.records_processed > 0
    assert stints_out.records_processed > 0
    assert set(laps_out.frame["compound"].unique()).issubset(
        {"SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET", "UNKNOWN"}
    )

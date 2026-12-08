"""Unit tests for pure-Python analytics with known synthetic answers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from f1_intelligence.analytics import (
    analyze_pit_stops,
    analyze_tyre_degradation,
    compare_driver_telemetry,
    compare_drivers,
    compute_lap_delta,
    extract_safety_car_laps,
)


def _synthetic_race_laps() -> pd.DataFrame:
    # 10 laps race: VER starts P2 finishes P1; NOR starts P1 finishes P2.
    # Fuel burn = 0.055 s/lap; VER has +0.10 s/lap true tyre degradation;
    # So net observed slope is +0.10 - 0.055 = +0.045 s/lap.
    rows = []
    total_laps = 10
    for lap in range(1, total_laps + 1):
        # Lap 5 is pit in for VER, Lap 6 is pit out (clean=False). Lap 8 is SC ("4").
        is_pit_in = lap == 5
        is_pit_out = lap == 6
        status = "4" if lap == 8 else "1"
        is_clean_v = (lap > 1) and (not is_pit_in) and (not is_pit_out) and (status == "1")
        stint = 1 if lap <= 5 else 2
        tyre_life = lap if stint == 1 else lap - 5
        ver_time = 90.0 + 0.055 * (total_laps - lap) + 0.10 * tyre_life
        if is_pit_in:
            ver_time = 102.0
        elif is_pit_out:
            ver_time = 100.0
        elif status == "4":
            ver_time = 120.0

        rows.append(
            {
                "season": 2025,
                "round": 1,
                "driver": "VER",
                "team": "Red Bull",
                "lap_number": lap,
                "lap_time_s": ver_time,
                "sector1_s": ver_time / 3.0,
                "sector2_s": ver_time / 3.0,
                "sector3_s": ver_time / 3.0,
                "stint": stint,
                "compound": "SOFT" if stint == 1 else "HARD",
                "tyre_life": tyre_life,
                "is_in_lap": is_pit_in,
                "is_out_lap": is_pit_out,
                "track_status": status,
                "position": 2 if lap < 7 else 1,
                "is_clean": is_clean_v,
            }
        )
        nor_time = 90.5 + 0.055 * (total_laps - lap) + 0.05 * lap
        if status == "4":
            nor_time = 120.5
        rows.append(
            {
                "season": 2025,
                "round": 1,
                "driver": "NOR",
                "team": "McLaren",
                "lap_number": lap,
                "lap_time_s": nor_time,
                "sector1_s": nor_time / 3.0,
                "sector2_s": nor_time / 3.0,
                "sector3_s": nor_time / 3.0,
                "stint": 1,
                "compound": "MEDIUM",
                "tyre_life": lap,
                "is_in_lap": False,
                "is_out_lap": False,
                "track_status": status,
                "position": 1 if lap < 7 else 2,
                "is_clean": (lap > 1) and (status == "1"),
            }
        )
    return pd.DataFrame(rows)


def test_compare_drivers_and_lap_delta() -> None:
    laps = _synthetic_race_laps()
    results = pd.DataFrame(
        [
            {"driver_code": "VER", "grid": 2, "position": 1},
            {"driver_code": "NOR", "grid": 1, "position": 2},
        ]
    )
    comp = compare_drivers(laps, ["VER", "NOR"], results_df=results)
    assert len(comp) == 2
    ver, nor = comp[0], comp[1]
    assert ver.position_change == 1
    assert nor.position_change == -1
    assert ver.clean_laps == 6
    assert nor.clean_laps == 8
    assert ver.median_lap_s is not None and ver.iqr_lap_s is not None

    delta = compute_lap_delta(laps, "VER", "NOR", clean_only=True)
    assert len(delta) == 6
    assert np.isclose(delta["cumulative_delta_s"].iloc[-1], delta["delta_b_minus_a_s"].sum())


def test_tyre_degradation_recovers_exact_synthetic_slope() -> None:
    laps = _synthetic_race_laps()
    stint_est, comp_est, _ = analyze_tyre_degradation(
        laps, fuel_correction_s_per_lap=0.055, min_clean_laps_per_stint=3
    )
    ver_stint1 = next(s for s in stint_est if s.driver == "VER" and s.stint == 1)
    assert ver_stint1.fuel_corrected_slope_s_per_lap == pytest.approx(0.10, abs=1e-6)
    assert ver_stint1.r2 == pytest.approx(1.0, abs=1e-6)

    nor_stint1 = next(s for s in stint_est if s.driver == "NOR" and s.stint == 1)
    assert nor_stint1.fuel_corrected_slope_s_per_lap == pytest.approx(0.05, abs=1e-6)

    med_comp = next(c for c in comp_est if c.compound == "MEDIUM")
    assert med_comp.estimated_deg_s_per_lap == pytest.approx(0.05, abs=1e-6)


def test_pit_stop_and_safety_car_extraction() -> None:
    laps = _synthetic_race_laps()
    pit_summary = analyze_pit_stops(laps)
    assert pit_summary.total_pit_stops == 1
    assert pit_summary.green_pit_stops == 1
    assert pit_summary.sc_vsc_pit_stops == 0
    assert pit_summary.median_green_loss_s is not None and pit_summary.median_green_loss_s > 15.0

    sc = extract_safety_car_laps(laps)
    assert sc["lap_number"].tolist() == [8]
    assert sc["event_type"].tolist() == ["Safety Car"]


def test_compare_driver_telemetry_aligns_distance_and_flags_missing_channels() -> None:
    d = [0.0, 500.0, 1000.0]
    sample_a = {
        "driver": "VER",
        "lap_number": 12,
        "channels": ["Distance", "Speed", "Throttle"],
        "telemetry": [
            {"Distance": d[0], "SessionTime": 100.0, "Speed": 200.0, "Throttle": 100.0},
            {"Distance": d[1], "SessionTime": 108.0, "Speed": 250.0, "Throttle": 100.0},
            {"Distance": d[2], "SessionTime": 115.0, "Speed": 280.0, "Throttle": 100.0},
        ],
    }
    sample_b = {
        "driver": "NOR",
        "lap_number": 12,
        "channels": ["Distance", "Speed"],
        "telemetry": [
            {"Distance": d[0], "SessionTime": 200.0, "Speed": 195.0},
            {"Distance": d[1], "SessionTime": 208.5, "Speed": 245.0},
            {"Distance": d[2], "SessionTime": 216.0, "Speed": 275.0},
        ],
    }
    comp = compare_driver_telemetry(sample_a, sample_b)
    assert "Brake" in comp.unavailable_channels_a
    assert "Throttle" in comp.unavailable_channels_b
    assert not comp.delta_frame.empty
    assert comp.delta_frame["delta_b_minus_a_s"].iloc[-1] == pytest.approx(1.0, abs=1e-6)

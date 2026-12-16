"""Data-driven calibration from race laps and historical race backtesting."""

from __future__ import annotations

import numpy as np
import pandas as pd

from f1_intelligence.analytics import (
    DEFAULT_FUEL_CORRECTION_S_PER_LAP,
    analyze_pit_stops,
    analyze_tyre_degradation,
)
from f1_intelligence.simulation.engine import simulate_strategy
from f1_intelligence.simulation.models import (
    BacktestResult,
    PitStopLossConfig,
    SafetyCarScenario,
    SimulationConfig,
    StrategyPlan,
    TyreCompoundProfile,
)

DEFAULT_COMPOUND_DELTAS = {
    "SOFT": (-0.65, 0.085),
    "MEDIUM": (0.0, 0.055),
    "HARD": (0.45, 0.032),
    "INTERMEDIATE": (6.0, 0.045),
    "WET": (12.0, 0.040),
}


def calibrate_race_simulation_inputs(
    laps_df: pd.DataFrame,
    *,
    fuel_correction_s_per_lap: float = DEFAULT_FUEL_CORRECTION_S_PER_LAP,
) -> tuple[dict[str, TyreCompoundProfile], PitStopLossConfig, int]:
    """Calibrate compound profiles, pit-stop losses, and total laps from observed laps."""
    if laps_df.empty:
        raise ValueError("Cannot calibrate strategy simulator on an empty laps DataFrame.")

    total_laps = int(laps_df["lap_number"].max())
    _, comp_est, clean_df = analyze_tyre_degradation(
        laps_df, fuel_correction_s_per_lap=fuel_correction_s_per_lap
    )
    pit_summary = analyze_pit_stops(laps_df)

    # Anchor base pace at lap 1 fuel-corrected level.
    anchor_pace = (
        float(clean_df["fuel_corrected_lap_s"].median())
        if not clean_df.empty
        else float(laps_df["lap_time_s"].dropna().median())
    )
    profiles: dict[str, TyreCompoundProfile] = {}

    for comp in comp_est:
        c_key = comp.compound.upper()
        comp_clean = clean_df[clean_df["compound"].astype(str).str.upper() == c_key]
        base_pace = (
            float(comp_clean["fuel_corrected_lap_s"].quantile(0.25))
            if not comp_clean.empty
            else anchor_pace
        )
        slope = (
            max(0.0, float(comp.estimated_deg_s_per_lap))
            if comp.estimated_deg_s_per_lap is not None
            else DEFAULT_COMPOUND_DELTAS.get(c_key, (0.0, 0.055))[1]
        )
        noise_std = (
            float(np.clip(comp_clean["fuel_corrected_lap_s"].std(ddof=1), 0.15, 1.5))
            if len(comp_clean) > 3
            else 0.35
        )
        profiles[c_key] = TyreCompoundProfile(
            compound=c_key,
            base_pace_s=base_pace,
            deg_slope_s_per_lap=slope,
            lap_noise_std_s=noise_std,
            deg_uncertainty_std_s=0.015,
        )

    for c_key, (delta_s, default_slope) in DEFAULT_COMPOUND_DELTAS.items():
        if c_key not in profiles:
            profiles[c_key] = TyreCompoundProfile(
                compound=c_key,
                base_pace_s=max(10.0, anchor_pace + delta_s),
                deg_slope_s_per_lap=default_slope,
                lap_noise_std_s=0.35,
                deg_uncertainty_std_s=0.02,
            )

    green_loss = (
        pit_summary.median_green_loss_s if pit_summary.median_green_loss_s is not None else 21.5
    )
    sc_loss = (
        pit_summary.median_sc_vsc_loss_s
        if pit_summary.median_sc_vsc_loss_s is not None
        else max(8.0, green_loss * 0.55)
    )
    pit_cfg = PitStopLossConfig(
        green_pit_loss_s=float(green_loss),
        sc_pit_loss_s=float(sc_loss),
        vsc_pit_loss_s=float(sc_loss + 2.0),
    )
    return profiles, pit_cfg, total_laps


def _extract_driver_actual_strategy(driver_laps: pd.DataFrame) -> tuple[list[str], list[int]]:
    ordered = driver_laps.sort_values("lap_number")
    compounds: list[str] = []
    pit_laps: list[int] = []
    for _, grp in ordered.groupby("stint", sort=True):
        comp = str(grp["compound"].mode().iat[0]) if not grp["compound"].isna().all() else "MEDIUM"
        compounds.append(comp.upper())
        max_lap = int(grp["lap_number"].max())
        pit_laps.append(max_lap)
    if pit_laps:
        pit_laps = pit_laps[:-1]
    return compounds, pit_laps


def backtest_historical_race(
    laps_df: pd.DataFrame,
    *,
    driver: str,
    calibration_laps_df: pd.DataFrame | None = None,
    n_simulations: int = 300,
    seed: int = 42,
) -> BacktestResult:
    """Backtest simulator against an observed driver's race time without self-leakage.

    If `calibration_laps_df` is omitted, calibration uses all *other* drivers in `laps_df`
    so the target driver's own realization is excluded from calibration.
    """
    driver_laps = laps_df[laps_df["driver"] == driver].sort_values("lap_number")
    if driver_laps.empty:
        raise ValueError(f"No laps found for driver '{driver}' to backtest.")

    if calibration_laps_df is not None and not calibration_laps_df.empty:
        cal_df = calibration_laps_df
        cal_note = "Calibrated on separate historical calibration events."
    else:
        others = laps_df[laps_df["driver"] != driver]
        cal_df = others if not others.empty else laps_df
        cal_note = f"Calibrated on non-{driver} field laps (target driver excluded)."

    profiles, pit_cfg, total_laps = calibrate_race_simulation_inputs(cal_df)
    actual_compounds, actual_pit_laps = _extract_driver_actual_strategy(driver_laps)
    observed_total = float(driver_laps["lap_time_s"].dropna().sum())

    plan = StrategyPlan(
        name=f"{driver} Actual",
        compounds=actual_compounds,
        pit_laps=[lap for lap in actual_pit_laps if 1 < lap < total_laps],
    )
    if len(plan.compounds) != len(plan.pit_laps) + 1:
        plan = StrategyPlan(
            name=f"{driver} Actual",
            compounds=actual_compounds[: len(plan.pit_laps) + 1],
            pit_laps=plan.pit_laps,
        )

    sim_res = simulate_strategy(
        plan,
        SimulationConfig(
            total_laps=int(driver_laps["lap_number"].max()),
            n_simulations=n_simulations,
            seed=seed,
            sc_scenario=SafetyCarScenario(mode="none"),
            pit_config=pit_cfg,
            compound_profiles=profiles,
        ),
    )
    abs_err = abs(sim_res.median_total_time_s - observed_total)
    rel_pct = (abs_err / observed_total * 100.0) if observed_total > 0 else 0.0
    return BacktestResult(
        driver=driver,
        actual_compounds=plan.compounds,
        actual_pit_laps=plan.pit_laps,
        observed_total_time_s=observed_total,
        simulated_median_time_s=sim_res.median_total_time_s,
        simulated_p05_time_s=sim_res.p05_time_s,
        simulated_p95_time_s=sim_res.p95_time_s,
        absolute_error_s=abs_err,
        relative_error_pct=rel_pct,
        within_90pct_interval=sim_res.p05_time_s <= observed_total <= sim_res.p95_time_s,
        calibration_source_note=cal_note,
    )

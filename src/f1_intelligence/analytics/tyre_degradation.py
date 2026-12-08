"""Tyre degradation estimation distinguishing observed pace from modeled degradation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

DEFAULT_FUEL_CORRECTION_S_PER_LAP = 0.055


@dataclass(frozen=True)
class StintDegradationEstimate:
    """Estimated tyre degradation slope for one driver stint."""

    driver: str
    stint: int
    compound: str
    n_clean_laps: int
    observed_mean_lap_s: float
    observed_first_lap_s: float
    observed_last_lap_s: float
    observed_delta_s: float
    fuel_corrected_slope_s_per_lap: float | None
    slope_ci_low_s_per_lap: float | None
    slope_ci_high_s_per_lap: float | None
    r2: float | None
    assumption_note: str


@dataclass(frozen=True)
class CompoundDegradationEstimate:
    """Aggregated compound-level degradation summary across drivers in a race."""

    compound: str
    n_stints: int
    n_clean_laps: int
    median_clean_lap_s: float
    estimated_deg_s_per_lap: float | None
    ci_low_s_per_lap: float | None
    ci_high_s_per_lap: float | None
    assumption_note: str


def _fit_slope_with_ci(
    x: np.ndarray, y: np.ndarray
) -> tuple[float | None, float | None, float | None, float | None]:
    if len(x) < 3 or np.ptp(x) == 0:
        return None, None, None, None
    res = stats.linregress(x, y)
    slope = float(res.slope)
    r2 = float(res.rvalue**2) if not np.isnan(res.rvalue) else None
    stderr = float(res.stderr) if not np.isnan(res.stderr) else None
    if stderr is None or len(x) <= 2:
        return slope, None, None, r2
    t_crit = float(stats.t.ppf(0.975, df=len(x) - 2))
    return slope, slope - t_crit * stderr, slope + t_crit * stderr, r2


def analyze_tyre_degradation(
    laps_df: pd.DataFrame,
    *,
    fuel_correction_s_per_lap: float = DEFAULT_FUEL_CORRECTION_S_PER_LAP,
    min_clean_laps_per_stint: int = 3,
) -> tuple[list[StintDegradationEstimate], list[CompoundDegradationEstimate], pd.DataFrame]:
    """Compute stint-level and compound-level tyre degradation from clean laps.

    Explicitly separates:
      - Observed pace (`lap_time_s`)
      - Estimated fuel-corrected lap time (`lap_time_s - fuel_correction * (race_laps - lap)`)
        so fuel burn (~0.055 s/lap by default) does not mask real tyre wear.
    """
    if laps_df.empty:
        return [], [], pd.DataFrame()

    total_laps = int(laps_df["lap_number"].max())
    clean = laps_df[
        laps_df["is_clean"].astype(bool) & laps_df["lap_time_s"].notna() & laps_df["stint"].notna()
    ].copy()
    if clean.empty:
        return [], [], pd.DataFrame()

    clean["tyre_age"] = clean["tyre_life"].fillna(clean["lap_number"]).astype(float)
    clean["fuel_burn_adjustment_s"] = fuel_correction_s_per_lap * (
        total_laps - clean["lap_number"].astype(float)
    )
    # Remove fuel-weight advantage from later laps so residual trend reflects tyre wear.
    clean["fuel_corrected_lap_s"] = clean["lap_time_s"].astype(float) - (
        fuel_correction_s_per_lap * (total_laps - clean["lap_number"].astype(float))
    )

    assumption = (
        f"Clean laps only; linear fuel-burn correction of {fuel_correction_s_per_lap:.3f} s/lap "
        "(unobserved fuel mass proxy). Minimum 3 clean laps required for slope estimation."
    )

    stint_estimates: list[StintDegradationEstimate] = []
    for (driver, stint), grp in clean.groupby(["driver", "stint"]):
        grp = grp.sort_values("lap_number")
        compound = (
            str(grp["compound"].mode().iat[0]) if not grp["compound"].isna().all() else "UNKNOWN"
        )
        obs = grp["lap_time_s"].astype(float).to_numpy()
        x = grp["tyre_age"].to_numpy()
        y_corr = grp["fuel_corrected_lap_s"].to_numpy()

        slope, ci_lo, ci_hi, r2 = (
            _fit_slope_with_ci(x, y_corr)
            if len(grp) >= min_clean_laps_per_stint
            else (None, None, None, None)
        )
        stint_estimates.append(
            StintDegradationEstimate(
                driver=str(driver),
                stint=int(stint),
                compound=compound,
                n_clean_laps=len(grp),
                observed_mean_lap_s=float(np.mean(obs)),
                observed_first_lap_s=float(obs[0]),
                observed_last_lap_s=float(obs[-1]),
                observed_delta_s=float(obs[-1] - obs[0]),
                fuel_corrected_slope_s_per_lap=slope,
                slope_ci_low_s_per_lap=ci_lo,
                slope_ci_high_s_per_lap=ci_hi,
                r2=r2,
                assumption_note=assumption,
            )
        )

    compound_estimates: list[CompoundDegradationEstimate] = []
    for compound, grp in clean.groupby("compound"):
        # Demean each driver-stint before pooling across drivers so car pace differences cancel out.
        grp = grp.copy()
        grp["stint_baseline_s"] = grp.groupby(["driver", "stint"])[
            "fuel_corrected_lap_s"
        ].transform("median")
        grp["pace_delta_in_stint_s"] = grp["fuel_corrected_lap_s"] - grp["stint_baseline_s"]
        x = grp["tyre_age"].to_numpy()
        y = grp["pace_delta_in_stint_s"].to_numpy()
        slope, ci_lo, ci_hi, _ = _fit_slope_with_ci(x, y)
        compound_estimates.append(
            CompoundDegradationEstimate(
                compound=str(compound),
                n_stints=int(grp.groupby(["driver", "stint"]).ngroups),
                n_clean_laps=len(grp),
                median_clean_lap_s=float(grp["lap_time_s"].median()),
                estimated_deg_s_per_lap=slope,
                ci_low_s_per_lap=ci_lo,
                ci_high_s_per_lap=ci_hi,
                assumption_note=assumption,
            )
        )

    return stint_estimates, compound_estimates, clean

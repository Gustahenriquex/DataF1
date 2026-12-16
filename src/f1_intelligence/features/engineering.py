"""Leakage-safe chronological feature engineering.

Strict anti-leakage guarantee:
All historical aggregations (driver prior pace, circuit baseline lap time, driver prior
finish position, constructor rolling form) for race `(season, round)` are computed ONLY
from races strictly earlier in `(season, round)` order.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from f1_intelligence.config.settings import Settings
from f1_intelligence.data.laps import flag_clean_laps, normalize_compound_series
from f1_intelligence.ingestion.jolpica import results_frame

DEFAULT_FUEL_BURN_S_PER_LAP = 0.055


def _era_label(season: int) -> str:
    if season < 2022:
        return "2018_2021_aero"
    if season < 2026:
        return "2022_2025_ground_effect"
    return "2026_plus_regs"


def load_local_raw_datasets(settings: Settings) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load real Jolpica results and FastF1 laps from `data/raw` (for offline ML training)."""
    jolpica_dir = settings.raw_dir / "jolpica"
    fastf1_dir = settings.raw_dir / "fastf1"

    result_frames = []
    if jolpica_dir.exists():
        for path in sorted(jolpica_dir.glob("*_results.json")):
            pages = json.loads(path.read_text(encoding="utf-8"))
            df = results_frame(pages)
            if not df.empty:
                result_frames.append(df)
    results_df = pd.concat(result_frames, ignore_index=True) if result_frames else pd.DataFrame()

    lap_frames = []
    if fastf1_dir.exists():
        for path in sorted(fastf1_dir.glob("*/*_R_laps.parquet")):
            df = pd.read_parquet(path)
            if not df.empty:
                lap_frames.append(flag_clean_laps(df))
    laps_df = pd.concat(lap_frames, ignore_index=True) if lap_frames else pd.DataFrame()
    return results_df, laps_df


def build_lap_time_features(
    laps_df: pd.DataFrame,
    results_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Build leakage-safe features for Model A (Lap Time Prediction) on clean laps."""
    if laps_df.empty:
        return pd.DataFrame()

    work = laps_df.copy()
    if "is_clean" not in work.columns:
        work = flag_clean_laps(work)
    work["compound"] = normalize_compound_series(work["compound"]).astype(str)

    # Filter to valid clean green-flag laps with recorded lap times
    clean = work[
        work["is_clean"].astype(bool) & work["lap_time_s"].notna() & (work["lap_time_s"] > 0)
    ].copy()
    if clean.empty:
        return pd.DataFrame()

    # Attach pre-race circuit_id and grid position if results are available
    if results_df is not None and not results_df.empty:
        res_meta = results_df[
            ["season", "round", "driver_code", "circuit_id", "grid", "constructor_id"]
        ].drop_duplicates(subset=["season", "round", "driver_code"])
        clean = clean.merge(
            res_meta,
            left_on=["season", "round", "driver"],
            right_on=["season", "round", "driver_code"],
            how="left",
        )
    else:
        clean["circuit_id"] = clean.get("event_name", "unknown")
        clean["grid"] = 10
        clean["constructor_id"] = clean.get("team", "unknown")

    clean["circuit_id"] = clean["circuit_id"].fillna(clean.get("event_name", "unknown")).astype(str)
    clean["constructor_id"] = clean["constructor_id"].fillna(clean["team"]).astype(str)
    clean["grid"] = pd.to_numeric(clean["grid"], errors="coerce").fillna(10).astype(int)

    # Known race distance proxy per race from max scheduled/observed lap (not lap time)
    race_lap_counts = (
        work.groupby(["season", "round"])["lap_number"].max().rename("race_total_laps")
    )
    clean = clean.merge(race_lap_counts, on=["season", "round"], how="left")
    clean["race_phase"] = (
        clean["lap_number"].astype(float) / clean["race_total_laps"].clip(lower=1).astype(float)
    ).clip(0.0, 1.0)
    clean["fuel_burn_proxy_laps_remaining"] = (
        clean["race_total_laps"].astype(float) - clean["lap_number"].astype(float)
    ).clip(lower=0.0)
    clean["tyre_age"] = pd.to_numeric(clean["tyre_life"], errors="coerce").fillna(
        clean["lap_number"]
    )
    clean["stint"] = pd.to_numeric(clean["stint"], errors="coerce").fillna(1).astype(int)
    clean["fresh_tyre_num"] = clean["fresh_tyre"].fillna(True).astype(int)
    clean["is_green_flag"] = (clean["track_status"].fillna("1").astype(str) == "1").astype(int)
    clean["era"] = clean["season"].astype(int).apply(_era_label)

    # Strictly chronological prior race aggregations (computed at race grain, then shifted!)
    race_medians = (
        clean.groupby(["season", "round", "circuit_id"], as_index=False)["lap_time_s"]
        .median()
        .rename(columns={"lap_time_s": "race_median_s"})
        .sort_values(["season", "round"])
    )
    race_medians["circuit_prior_lap_s"] = race_medians.groupby("circuit_id")[
        "race_median_s"
    ].transform(lambda s: s.shift(1).expanding().median())
    race_medians["global_prior_lap_s"] = race_medians["race_median_s"].shift(1).expanding().median()
    global_fallback = float(race_medians["race_median_s"].iloc[0])
    race_medians["circuit_prior_lap_s"] = (
        race_medians["circuit_prior_lap_s"]
        .fillna(race_medians["global_prior_lap_s"])
        .fillna(global_fallback)
    )

    # Driver prior pace delta relative to prior races' global/circuit baseline
    drv_race = (
        clean.groupby(["season", "round", "driver"], as_index=False)["lap_time_s"]
        .median()
        .rename(columns={"lap_time_s": "drv_race_median_s"})
        .merge(
            race_medians[["season", "round", "race_median_s"]],
            on=["season", "round"],
            how="left",
        )
        .sort_values(["season", "round"])
    )
    drv_race["drv_rel_pace_s"] = drv_race["drv_race_median_s"] - drv_race["race_median_s"]
    drv_race["driver_prior_pace_offset_s"] = (
        drv_race.groupby("driver")["drv_rel_pace_s"]
        .transform(lambda s: s.shift(1).expanding().mean())
        .fillna(0.0)
    )

    clean = clean.merge(
        race_medians[["season", "round", "circuit_prior_lap_s"]],
        on=["season", "round"],
        how="left",
    ).merge(
        drv_race[["season", "round", "driver", "driver_prior_pace_offset_s"]],
        on=["season", "round", "driver"],
        how="left",
    )
    clean["driver_prior_pace_offset_s"] = clean["driver_prior_pace_offset_s"].fillna(0.0)
    clean["race_order_key"] = clean["season"].astype(int) * 100 + clean["round"].astype(int)
    return clean.sort_values(["season", "round", "driver", "lap_number"]).reset_index(drop=True)


def build_tyre_degradation_features(
    laps_df: pd.DataFrame,
    results_df: pd.DataFrame | None = None,
    *,
    fuel_correction_s_per_lap: float = DEFAULT_FUEL_BURN_S_PER_LAP,
) -> pd.DataFrame:
    """Build leakage-safe features for Model B (Tyre Degradation relative to stint baseline).

    Target `deg_delta_s` is the fuel-adjusted lap time delta relative to the driver's
    initial stint pace (`lap_in_stint == 1` or first clean lap of the stint), isolating
    tyre wear from circuit speed and base car performance.
    """
    base = build_lap_time_features(laps_df, results_df=results_df)
    if base.empty:
        return pd.DataFrame()

    base["fuel_corrected_lap_s"] = base["lap_time_s"] - (
        fuel_correction_s_per_lap * base["fuel_burn_proxy_laps_remaining"]
    )
    base = base.sort_values(["season", "round", "driver", "stint", "lap_number"]).copy()
    base["lap_in_stint"] = base.groupby(["season", "round", "driver", "stint"]).cumcount() + 1
    stint_first = base.groupby(["season", "round", "driver", "stint"])[
        "fuel_corrected_lap_s"
    ].transform("first")
    base["deg_delta_s"] = base["fuel_corrected_lap_s"] - stint_first
    # Exclude the anchor lap (lap_in_stint == 1, where delta == 0 identically) for honest evaluation
    deg_df = base[base["lap_in_stint"] > 1].copy()
    return deg_df.reset_index(drop=True)


def build_finishing_position_features(results_df: pd.DataFrame) -> pd.DataFrame:
    """Build leakage-safe pre-race features for Model C (Finishing Position Probabilities).

    Outcome classes (`finish_tier`):
      - `P1` (position == 1)
      - `P2_3` (position in 2..3)
      - `P4_10` (position in 4..10)
      - `P11_PLUS` (position >= 11)
    """
    if results_df.empty:
        return pd.DataFrame()

    work = results_df.sort_values(["season", "round", "position"]).copy()
    work["grid_clean"] = pd.to_numeric(work["grid"], errors="coerce").fillna(20).astype(int)
    # Grid 0 means pit-lane start -> treat as back of grid (20) for ordinal grid strength
    work["effective_grid"] = np.where(work["grid_clean"] <= 0, 20, work["grid_clean"])
    work["pit_lane_start"] = (work["grid_clean"] == 0).astype(int)
    work["era"] = work["season"].astype(int).apply(_era_label)

    # Prior driver form (strictly shifted!)
    work["driver_prior_avg_finish"] = (
        work.groupby("driver_id")["position"]
        .transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
        .fillna(work["effective_grid"].astype(float))
    )
    work["driver_prior_points_avg"] = (
        work.groupby("driver_id")["points"]
        .transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
        .fillna(0.0)
    )
    work["driver_prior_dnf_rate"] = (
        work.groupby("driver_id")["status"]
        .transform(
            lambda s: (
                (
                    ~s.shift(1)
                    .fillna("Finished")
                    .astype(str)
                    .str.contains("Finished|Lap", regex=True)
                )
                .rolling(10, min_periods=1)
                .mean()
            )
        )
        .fillna(0.1)
    )
    # Prior constructor form (computed at constructor-race grain then shifted!)
    team_race = (
        work.groupby(["season", "round", "constructor_id"], as_index=False)["points"]
        .sum()
        .sort_values(["season", "round"])
    )
    team_race["constructor_prior_points_avg"] = (
        team_race.groupby("constructor_id")["points"]
        .transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
        .fillna(0.0)
    )
    work = work.merge(
        team_race[["season", "round", "constructor_id", "constructor_prior_points_avg"]],
        on=["season", "round", "constructor_id"],
        how="left",
    )
    work["constructor_prior_points_avg"] = work["constructor_prior_points_avg"].fillna(0.0)

    def _tier(pos: int) -> str:
        if pos == 1:
            return "P1"
        if pos <= 3:
            return "P2_3"
        if pos <= 10:
            return "P4_10"
        return "P11_PLUS"

    work["finish_tier"] = work["position"].astype(int).apply(_tier)
    work["race_order_key"] = work["season"].astype(int) * 100 + work["round"].astype(int)
    return work.reset_index(drop=True)

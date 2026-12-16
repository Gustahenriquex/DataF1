"""Driver race pace, consistency, sector splits, and lap-delta analytics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class DriverComparisonMetrics:
    """Comprehensive race pace & consistency metrics for one driver in a race."""

    driver: str
    team: str | None
    total_laps: int
    clean_laps: int
    avg_lap_s: float | None
    median_lap_s: float | None
    fastest_lap_s: float | None
    std_lap_s: float | None
    iqr_lap_s: float | None
    consistency_cv_pct: float | None
    median_s1_s: float | None
    median_s2_s: float | None
    median_s3_s: float | None
    best_s1_s: float | None
    best_s2_s: float | None
    best_s3_s: float | None
    start_position: int | None
    end_position: int | None
    position_change: int | None


def _safe_float(val: Any) -> float | None:
    if val is None or pd.isna(val):
        return None
    return float(val)


def compare_drivers(
    laps_df: pd.DataFrame,
    drivers: list[str],
    results_df: pd.DataFrame | None = None,
) -> list[DriverComparisonMetrics]:
    """Compute pace, consistency, sector performance, and position changes for >=1 drivers."""
    if laps_df.empty or not drivers:
        return []

    results_lookup: dict[str, dict[str, Any]] = {}
    if results_df is not None and not results_df.empty:
        for row in results_df.to_dict("records"):
            code = str(row.get("driver_code") or "").upper()
            if code:
                results_lookup[code] = row

    metrics: list[DriverComparisonMetrics] = []
    for drv in drivers:
        d_upper = drv.upper()
        sub = laps_df[laps_df["driver"].astype(str).str.upper() == d_upper].sort_values(
            "lap_number"
        )
        if sub.empty:
            continue
        clean = sub[sub["is_clean"].astype(bool) & sub["lap_time_s"].notna()]
        times = clean["lap_time_s"].astype(float)

        avg_lap = _safe_float(times.mean()) if not times.empty else None
        med_lap = _safe_float(times.median()) if not times.empty else None
        fastest = (
            _safe_float(sub["lap_time_s"].dropna().min())
            if sub["lap_time_s"].notna().any()
            else None
        )
        std_lap = _safe_float(times.std(ddof=1)) if len(times) >= 2 else None
        iqr_lap = (
            float(np.percentile(times, 75) - np.percentile(times, 25)) if len(times) >= 2 else None
        )
        cv_pct = (std_lap / avg_lap * 100.0) if (std_lap is not None and avg_lap) else None

        def _sec_stats(
            col: str, frame: pd.DataFrame = clean, full: pd.DataFrame = sub
        ) -> tuple[float | None, float | None]:
            if col not in full.columns:
                return None, None
            c_vals = frame[col].dropna().astype(float)
            f_vals = full[col].dropna().astype(float)
            return (
                _safe_float(c_vals.median()) if not c_vals.empty else None,
                _safe_float(f_vals.min()) if not f_vals.empty else None,
            )

        med_s1, best_s1 = _sec_stats("sector1_s")
        med_s2, best_s2 = _sec_stats("sector2_s")
        med_s3, best_s3 = _sec_stats("sector3_s")

        res_row = results_lookup.get(d_upper, {})
        grid_pos = res_row.get("grid")
        fin_pos = res_row.get("position")
        if grid_pos is None and "position" in sub.columns and sub["position"].notna().any():
            grid_pos = int(sub["position"].dropna().iloc[0])
        if fin_pos is None and "position" in sub.columns and sub["position"].notna().any():
            fin_pos = int(sub["position"].dropna().iloc[-1])

        start_i = int(grid_pos) if grid_pos is not None and pd.notna(grid_pos) else None
        end_i = int(fin_pos) if fin_pos is not None and pd.notna(fin_pos) else None
        pos_change = (
            (start_i - end_i)
            if (start_i is not None and end_i is not None and start_i > 0)
            else None
        )
        team_val = (
            sub["team"].dropna().iloc[0]
            if "team" in sub.columns and sub["team"].notna().any()
            else None
        )

        metrics.append(
            DriverComparisonMetrics(
                driver=d_upper,
                team=str(team_val) if team_val is not None else None,
                total_laps=len(sub),
                clean_laps=len(clean),
                avg_lap_s=avg_lap,
                median_lap_s=med_lap,
                fastest_lap_s=fastest,
                std_lap_s=std_lap,
                iqr_lap_s=iqr_lap,
                consistency_cv_pct=cv_pct,
                median_s1_s=med_s1,
                median_s2_s=med_s2,
                median_s3_s=med_s3,
                best_s1_s=best_s1,
                best_s2_s=best_s2,
                best_s3_s=best_s3,
                start_position=start_i,
                end_position=end_i,
                position_change=pos_change,
            )
        )
    return metrics


def compute_lap_delta(
    laps_df: pd.DataFrame, driver_a: str, driver_b: str, *, clean_only: bool = True
) -> pd.DataFrame:
    """Compute per-lap time delta (`driver_b - driver_a`) and cumulative gap over shared laps."""
    if laps_df.empty:
        return pd.DataFrame()
    work = laps_df.copy()
    if clean_only:
        work = work[work["is_clean"].astype(bool)]
    a = work[work["driver"].astype(str).str.upper() == driver_a.upper()][
        ["lap_number", "lap_time_s"]
    ].rename(columns={"lap_time_s": "lap_time_a_s"})
    b = work[work["driver"].astype(str).str.upper() == driver_b.upper()][
        ["lap_number", "lap_time_s"]
    ].rename(columns={"lap_time_s": "lap_time_b_s"})
    merged = pd.merge(a, b, on="lap_number", how="inner").dropna().sort_values("lap_number")
    if merged.empty:
        return merged
    merged["delta_b_minus_a_s"] = merged["lap_time_b_s"] - merged["lap_time_a_s"]
    merged["cumulative_delta_s"] = merged["delta_b_minus_a_s"].cumsum()
    return merged


def extract_safety_car_laps(laps_df: pd.DataFrame) -> pd.DataFrame:
    """Extract laps flagged with Safety Car (4), VSC (6/7), or Red Flag (5) track statuses."""
    if laps_df.empty or "track_status" not in laps_df.columns:
        return pd.DataFrame(columns=["lap_number", "track_status", "event_type"])
    non_green = laps_df[laps_df["track_status"].fillna("1").astype(str) != "1"]
    if non_green.empty:
        return pd.DataFrame(columns=["lap_number", "track_status", "event_type"])
    grouped = (
        non_green.groupby("lap_number", as_index=False)["track_status"]
        .agg(lambda s: ",".join(sorted(set(s.astype(str)))))
        .sort_values("lap_number")
    )

    def _classify(status: str) -> str:
        if "5" in status:
            return "Red Flag"
        if "4" in status:
            return "Safety Car"
        if "6" in status or "7" in status:
            return "VSC"
        if "2" in status:
            return "Yellow Flag"
        return "Non-Green"

    grouped["event_type"] = grouped["track_status"].apply(_classify)
    return grouped

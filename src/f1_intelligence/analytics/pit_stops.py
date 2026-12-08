"""Pit-stop detection and green vs SC/VSC pit-lane time loss estimation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class PitStopSummary:
    """Aggregated pit-stop loss metrics for a race session."""

    total_pit_stops: int
    green_pit_stops: int
    sc_vsc_pit_stops: int
    median_green_loss_s: float | None
    mean_green_loss_s: float | None
    median_sc_vsc_loss_s: float | None
    pit_stops_df: pd.DataFrame
    methodology_note: str


def analyze_pit_stops(laps_df: pd.DataFrame) -> PitStopSummary:
    """Detect pit stops from in-lap/out-lap pairs and estimate relative pit-lane time loss.

    Relative pit-lane time loss for a driver stopping on lap `L` is:
        (lap_time[L] + lap_time[L+1]) - 2 * driver_median_clean_lap
    """
    note = (
        "Relative pit-lane loss = (in_lap_s + out_lap_s) - 2 * driver_median_clean_lap. "
        "Separates green-flag stops from Safety Car / VSC stops."
    )
    if laps_df.empty:
        return PitStopSummary(0, 0, 0, None, None, None, pd.DataFrame(), note)

    work = laps_df.sort_values(["driver", "lap_number"]).copy()
    is_in = (
        work["is_in_lap"].astype(bool)
        if "is_in_lap" in work.columns
        else work["pit_in_time_s"].notna()
    )
    is_out = (
        work["is_out_lap"].astype(bool)
        if "is_out_lap" in work.columns
        else work["pit_out_time_s"].notna()
    )
    work["_is_in"] = is_in
    work["_is_out"] = is_out

    clean_medians = (
        work[work["is_clean"].astype(bool) & work["lap_time_s"].notna()]
        .groupby("driver")["lap_time_s"]
        .median()
        .to_dict()
    )

    rows = []
    for driver, grp in work.groupby("driver"):
        grp = grp.reset_index(drop=True)
        baseline = clean_medians.get(driver)
        for idx in range(len(grp)):
            if not grp.loc[idx, "_is_in"]:
                continue
            row = grp.loc[idx]
            next_row = grp.loc[idx + 1] if idx + 1 < len(grp) else None
            status = str(row.get("track_status") or "1")
            under_sc = any(code in status for code in ("4", "6", "7"))
            loss_s: float | None = None
            if (
                baseline is not None
                and next_row is not None
                and bool(next_row["_is_out"])
                and pd.notna(row["lap_time_s"])
                and pd.notna(next_row["lap_time_s"])
            ):
                loss_s = max(
                    0.0,
                    float(row["lap_time_s"])
                    + float(next_row["lap_time_s"])
                    - 2.0 * float(baseline),
                )
            rows.append(
                {
                    "driver": driver,
                    "team": row.get("team"),
                    "pit_lap": int(row["lap_number"]),
                    "stint_before": int(row["stint"]) if pd.notna(row.get("stint")) else None,
                    "stint_after": (
                        int(next_row["stint"])
                        if next_row is not None and pd.notna(next_row.get("stint"))
                        else None
                    ),
                    "compound_before": row.get("compound"),
                    "compound_after": next_row.get("compound") if next_row is not None else None,
                    "track_status": status,
                    "under_safety_car": under_sc,
                    "pit_lane_loss_s": loss_s,
                }
            )

    pit_df = pd.DataFrame(rows)
    if pit_df.empty:
        return PitStopSummary(0, 0, 0, None, None, None, pit_df, note)

    green_losses = pit_df.loc[~pit_df["under_safety_car"], "pit_lane_loss_s"].dropna().astype(float)
    sc_losses = pit_df.loc[pit_df["under_safety_car"], "pit_lane_loss_s"].dropna().astype(float)
    return PitStopSummary(
        total_pit_stops=len(pit_df),
        green_pit_stops=int((~pit_df["under_safety_car"]).sum()),
        sc_vsc_pit_stops=int(pit_df["under_safety_car"].sum()),
        median_green_loss_s=float(np.median(green_losses)) if not green_losses.empty else None,
        mean_green_loss_s=float(np.mean(green_losses)) if not green_losses.empty else None,
        median_sc_vsc_loss_s=float(np.median(sc_losses)) if not sc_losses.empty else None,
        pit_stops_df=pit_df,
        methodology_note=note,
    )

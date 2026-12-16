"""Telemetry alignment, lap-delta calculation, and channel-availability reporting."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

EXPECTED_TELEMETRY_CHANNELS = ("Distance", "Speed", "Throttle", "Brake", "nGear", "RPM", "X", "Y")


@dataclass(frozen=True)
class TelemetryComparison:
    """Aligned telemetry comparison between two drivers on the same circuit/session."""

    driver_a: str
    driver_b: str
    lap_a: int | None
    lap_b: int | None
    available_channels_a: list[str]
    unavailable_channels_a: list[str]
    available_channels_b: list[str]
    unavailable_channels_b: list[str]
    frame_a: pd.DataFrame
    frame_b: pd.DataFrame
    delta_frame: pd.DataFrame


def compare_driver_telemetry(
    sample_a: dict[str, Any], sample_b: dict[str, Any]
) -> TelemetryComparison:
    """Align two telemetry payloads on Distance and compute `delta_b_minus_a_s`."""
    df_a = pd.DataFrame(sample_a.get("telemetry", []))
    df_b = pd.DataFrame(sample_b.get("telemetry", []))

    avail_a = list(sample_a.get("channels", []))
    avail_b = list(sample_b.get("channels", []))
    unavail_a = [c for c in EXPECTED_TELEMETRY_CHANNELS if c not in avail_a]
    unavail_b = [c for c in EXPECTED_TELEMETRY_CHANNELS if c not in avail_b]

    delta_df = pd.DataFrame()
    if (
        not df_a.empty
        and not df_b.empty
        and {"Distance", "SessionTime"}.issubset(df_a.columns)
        and {"Distance", "SessionTime"}.issubset(df_b.columns)
    ):
        a_sorted = df_a.sort_values("Distance").drop_duplicates("Distance")
        b_sorted = df_b.sort_values("Distance").drop_duplicates("Distance")
        t_a = a_sorted["SessionTime"].to_numpy(dtype=float) - float(a_sorted["SessionTime"].iloc[0])
        t_b = b_sorted["SessionTime"].to_numpy(dtype=float) - float(b_sorted["SessionTime"].iloc[0])
        d_min = max(float(a_sorted["Distance"].min()), float(b_sorted["Distance"].min()))
        d_max = min(float(a_sorted["Distance"].max()), float(b_sorted["Distance"].max()))
        if d_max > d_min:
            grid = np.linspace(d_min, d_max, num=250)
            interp_a = np.interp(grid, a_sorted["Distance"].to_numpy(dtype=float), t_a)
            interp_b = np.interp(grid, b_sorted["Distance"].to_numpy(dtype=float), t_b)
            delta_df = pd.DataFrame({"Distance": grid, "delta_b_minus_a_s": interp_b - interp_a})

    return TelemetryComparison(
        driver_a=str(sample_a.get("driver", "A")),
        driver_b=str(sample_b.get("driver", "B")),
        lap_a=sample_a.get("lap_number"),
        lap_b=sample_b.get("lap_number"),
        available_channels_a=avail_a,
        unavailable_channels_a=unavail_a,
        available_channels_b=avail_b,
        unavailable_channels_b=unavail_b,
        frame_a=df_a,
        frame_b=df_b,
        delta_frame=delta_df,
    )

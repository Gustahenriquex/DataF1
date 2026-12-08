"""Race lap and on-demand telemetry data from FastF1 (timing data exists from 2018 onwards)."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from f1_intelligence.config.settings import Settings
from f1_intelligence.data.laps import normalize_compound_series

logger = logging.getLogger(__name__)

FIRST_SEASON_WITH_TIMING = 2018

# FastF1 column -> our column. Timedeltas become float seconds.
LAP_COLUMNS = {
    "Driver": "driver",
    "DriverNumber": "driver_number",
    "Team": "team",
    "LapNumber": "lap_number",
    "LapTime": "lap_time_s",
    "Sector1Time": "sector1_s",
    "Sector2Time": "sector2_s",
    "Sector3Time": "sector3_s",
    "Stint": "stint",
    "Compound": "compound",
    "TyreLife": "tyre_life",
    "FreshTyre": "fresh_tyre",
    "PitInTime": "pit_in_time_s",
    "PitOutTime": "pit_out_time_s",
    "TrackStatus": "track_status",
    "Position": "position",
    "Deleted": "deleted",
    "IsAccurate": "is_accurate",
}
_INT_COLUMNS = ("lap_number", "stint", "tyre_life", "position")


def load_race_laps(season: int, round_: int, settings: Settings) -> pd.DataFrame:
    """Load race laps from FastF1 for a given season and round."""
    if season < FIRST_SEASON_WITH_TIMING:
        raise ValueError(f"FastF1 has no lap timing before {FIRST_SEASON_WITH_TIMING}")
    import fastf1  # heavy import, only when actually loading

    settings.fastf1_cache_path.mkdir(parents=True, exist_ok=True)
    fastf1.Cache.enable_cache(str(settings.fastf1_cache_path))
    fastf1.set_log_level("WARNING")

    session = fastf1.get_session(season, round_, "R")
    session.load(laps=True, telemetry=False, weather=False, messages=False)

    laps = pd.DataFrame(session.laps)[list(LAP_COLUMNS)].rename(columns=LAP_COLUMNS)
    return normalise_laps(laps, season, round_, session.event["EventName"])


def normalise_laps(laps: pd.DataFrame, season: int, round_: int, event_name: str) -> pd.DataFrame:
    """Normalize FastF1 lap dtypes, compounds, and keys."""
    laps = laps.copy()
    for col in laps.columns:
        if pd.api.types.is_timedelta64_dtype(laps[col]):
            laps[col] = laps[col].dt.total_seconds()
    for col in _INT_COLUMNS:
        laps[col] = pd.to_numeric(laps[col], errors="coerce").astype("Int64")
    laps["deleted"] = laps["deleted"].astype("boolean").fillna(False)
    laps["is_accurate"] = laps["is_accurate"].astype("boolean").fillna(False)
    laps["track_status"] = laps["track_status"].astype("string")
    if "compound" in laps.columns:
        laps["compound"] = normalize_compound_series(laps["compound"])
    laps.insert(0, "event_name", event_name)
    laps.insert(0, "round", round_)
    laps.insert(0, "season", season)
    logger.info("fastf1 laps", extra={"season": season, "round": round_, "rows": len(laps)})
    return laps


def load_telemetry_sample(
    season: int,
    round_: int,
    driver_code: str,
    settings: Settings,
    *,
    session_type: str = "R",
    lap_number: int | None = None,
) -> dict[str, Any]:
    """Load on-demand car telemetry for a driver's fastest or selected lap.

    Returns a dictionary with `available`, `channels`, `unavailable_channels`, `lap_number`,
    `lap_time_s`, and `telemetry` (list of records) so missing channels are explicitly reported.
    """
    if season < FIRST_SEASON_WITH_TIMING:
        return {
            "available": False,
            "reason": f"FastF1 telemetry is unavailable prior to {FIRST_SEASON_WITH_TIMING}.",
            "channels": [],
            "unavailable_channels": ["Speed", "Throttle", "Brake", "nGear", "RPM", "X", "Y"],
            "telemetry": [],
        }
    import fastf1

    settings.fastf1_cache_path.mkdir(parents=True, exist_ok=True)
    fastf1.Cache.enable_cache(str(settings.fastf1_cache_path))
    fastf1.set_log_level("WARNING")

    session = fastf1.get_session(season, round_, session_type)
    session.load(laps=True, telemetry=True, weather=False, messages=False)
    driver_laps = session.laps.pick_drivers(driver_code)
    if driver_laps.empty:
        return {
            "available": False,
            "reason": f"No laps found for driver {driver_code} in {season} R{round_:02d}.",
            "channels": [],
            "unavailable_channels": ["Speed", "Throttle", "Brake", "nGear", "RPM", "X", "Y"],
            "telemetry": [],
        }

    target_lap = (
        driver_laps[driver_laps["LapNumber"] == lap_number].iloc[0]
        if lap_number is not None and not driver_laps[driver_laps["LapNumber"] == lap_number].empty
        else driver_laps.pick_fastest()
    )
    if target_lap is None:
        return {
            "available": False,
            "reason": f"No valid lap available for telemetry for {driver_code}.",
            "channels": [],
            "unavailable_channels": ["Speed", "Throttle", "Brake", "nGear", "RPM", "X", "Y"],
            "telemetry": [],
        }

    tel = target_lap.get_telemetry()
    expected = ["Distance", "Speed", "Throttle", "Brake", "nGear", "RPM", "X", "Y"]
    available_channels = [c for c in expected if c in tel.columns and tel[c].notna().any()]
    unavailable_channels = [c for c in expected if c not in available_channels]

    cols = [c for c in ["SessionTime", *available_channels] if c in tel.columns]
    frame = tel[cols].copy()
    if "SessionTime" in frame.columns and pd.api.types.is_timedelta64_dtype(frame["SessionTime"]):
        frame["SessionTime"] = frame["SessionTime"].dt.total_seconds()
    if "Brake" in frame.columns:
        frame["Brake"] = frame["Brake"].astype(float)

    lap_time_val = target_lap.get("LapTime")
    lap_time_s = (
        float(lap_time_val.total_seconds())
        if hasattr(lap_time_val, "total_seconds") and pd.notna(lap_time_val)
        else None
    )
    return {
        "available": True,
        "season": season,
        "round": round_,
        "session_type": session_type,
        "driver": driver_code,
        "lap_number": int(target_lap["LapNumber"]),
        "lap_time_s": lap_time_s,
        "channels": available_channels,
        "unavailable_channels": unavailable_channels,
        "telemetry": frame.to_dict("records"),
    }

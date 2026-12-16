"""Warehouse, race analytics, and championship standings endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from api.dependencies import get_warehouse_service
from f1_intelligence.analytics import (
    DEFAULT_FUEL_CORRECTION_S_PER_LAP,
    analyze_pit_stops,
    analyze_tyre_degradation,
)
from f1_intelligence.exceptions import DataNotFoundError
from f1_intelligence.services import WarehouseService

router = APIRouter(prefix="/api/v1", tags=["warehouse"])


@router.get("/seasons")
def list_seasons(service: WarehouseService = Depends(get_warehouse_service)) -> list[int]:
    """List available F1 seasons in descending order."""
    return service.list_seasons()


@router.get("/races")
def list_races(
    season: int | None = Query(default=None, ge=1950, le=2100),
    service: WarehouseService = Depends(get_warehouse_service),
) -> list[dict[str, Any]]:
    """List races with lap-data availability flags."""
    return [r.model_dump() for r in service.list_races(season=season)]


@router.get("/races/{season}/{round_num}/results")
def get_race_results(
    season: int,
    round_num: int,
    service: WarehouseService = Depends(get_warehouse_service),
) -> list[dict[str, Any]]:
    """Get classified race results for a Grand Prix."""
    return [r.model_dump() for r in service.get_race_results(season=season, round_=round_num)]


@router.get("/races/{season}/{round_num}/pace")
def get_race_pace(
    season: int,
    round_num: int,
    service: WarehouseService = Depends(get_warehouse_service),
) -> list[dict[str, Any]]:
    """Get per-driver clean-lap race pace metrics."""
    rows = service.get_race_pace(season=season, round_=round_num)
    if not rows:
        raise DataNotFoundError(f"No race pace data for {season} R{round_num}.")
    return [r.model_dump() for r in rows]


@router.get("/races/{season}/{round_num}/stints")
def get_race_stints(
    season: int,
    round_num: int,
    service: WarehouseService = Depends(get_warehouse_service),
) -> list[dict[str, Any]]:
    """Get tyre stints for a Grand Prix."""
    rows = service.get_stints(season=season, round_=round_num)
    if not rows:
        raise DataNotFoundError(f"No stint data for {season} R{round_num}.")
    return [r.model_dump() for r in rows]


@router.get("/races/{season}/{round_num}/pit-stops")
def get_pit_stops(
    season: int,
    round_num: int,
    service: WarehouseService = Depends(get_warehouse_service),
) -> dict[str, Any]:
    """Get pit-stop loss summary (green vs SC/VSC) for a Grand Prix."""
    laps = service.get_laps_frame(season=season, round_=round_num)
    if laps.empty:
        raise DataNotFoundError(f"No lap timing data for {season} R{round_num}.")
    summary = analyze_pit_stops(laps)
    return {
        "total_pit_stops": summary.total_pit_stops,
        "green_pit_stops": summary.green_pit_stops,
        "sc_vsc_pit_stops": summary.sc_vsc_pit_stops,
        "median_green_loss_s": summary.median_green_loss_s,
        "mean_green_loss_s": summary.mean_green_loss_s,
        "median_sc_vsc_loss_s": summary.median_sc_vsc_loss_s,
        "methodology_note": summary.methodology_note,
        "stops": summary.pit_stops_df.to_dict("records"),
    }


@router.get("/races/{season}/{round_num}/tyre-degradation")
def get_tyre_degradation(
    season: int,
    round_num: int,
    fuel_correction: float = Query(default=DEFAULT_FUEL_CORRECTION_S_PER_LAP, ge=0.0, le=0.2),
    service: WarehouseService = Depends(get_warehouse_service),
) -> dict[str, Any]:
    """Get fuel-corrected compound & stint degradation estimates."""
    laps = service.get_laps_frame(season=season, round_=round_num)
    if laps.empty:
        raise DataNotFoundError(f"No lap timing data for {season} R{round_num}.")
    stint_est, comp_est, _ = analyze_tyre_degradation(
        laps, fuel_correction_s_per_lap=fuel_correction
    )
    return {
        "season": season,
        "round": round_num,
        "fuel_correction_s_per_lap": fuel_correction,
        "compounds": [c.__dict__ for c in comp_est],
        "stints": [s.__dict__ for s in stint_est],
    }


@router.get("/standings/drivers/{season}")
def get_driver_standings(
    season: int,
    service: WarehouseService = Depends(get_warehouse_service),
) -> list[dict[str, Any]]:
    """Get driver championship standings for a season."""
    rows = service.get_driver_standings(season)
    if not rows:
        raise DataNotFoundError(f"No driver standings for season {season}.")
    return [r.model_dump() for r in rows]


@router.get("/standings/constructors/{season}")
def get_constructor_standings(
    season: int,
    service: WarehouseService = Depends(get_warehouse_service),
) -> list[dict[str, Any]]:
    """Get constructor championship standings for a season."""
    rows = service.get_constructor_standings(season)
    if not rows:
        raise DataNotFoundError(f"No constructor standings for season {season}.")
    return [r.model_dump() for r in rows]

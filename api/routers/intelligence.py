"""ML inference, counterfactual strategy simulation, and AI Race Engineer endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from api.dependencies import get_ai_engineer, get_ml_service, get_warehouse_service
from api.schemas import (
    AIRaceEngineerRequest,
    LapTimePredictRequest,
    StrategySimulateRequest,
)
from f1_intelligence.ai import AIRaceEngineer
from f1_intelligence.exceptions import DataNotFoundError
from f1_intelligence.ml import MLInferenceService
from f1_intelligence.services import WarehouseService
from f1_intelligence.simulation import (
    SafetyCarScenario,
    SimulationConfig,
    StrategyPlan,
    calibrate_race_simulation_inputs,
    compare_strategies,
)

router = APIRouter(prefix="/api/v1", tags=["intelligence"])


@router.get("/ml/evaluation")
def get_ml_evaluation(ml_svc: MLInferenceService = Depends(get_ml_service)) -> dict[str, Any]:
    """Return chronological ML evaluation report for trained artifacts."""
    return ml_svc.get_evaluation_report()


@router.post("/ml/predict/lap-time")
def predict_lap_time(
    req: LapTimePredictRequest,
    ml_svc: MLInferenceService = Depends(get_ml_service),
) -> dict[str, Any]:
    """Predict clean lap time with empirical 90% residual interval."""
    return ml_svc.predict_lap_time(
        compound=req.compound,
        tyre_age=req.tyre_age,
        race_phase=req.race_phase,
        circuit_id=req.circuit_id,
        grid=req.grid,
    )


@router.post("/strategy/simulate")
def simulate_strategy(
    req: StrategySimulateRequest,
    service: WarehouseService = Depends(get_warehouse_service),
) -> dict[str, Any]:
    """Run data-calibrated counterfactual Monte Carlo strategy comparison."""
    laps = service.get_laps_frame(season=req.season, round_=req.round_)
    if laps.empty:
        raise DataNotFoundError(f"No FastF1 lap data found for {req.season} R{req.round_}.")
    profiles, pit_cfg, total_laps = calibrate_race_simulation_inputs(laps)
    plans = [
        StrategyPlan(name=s.name, compounds=s.compounds, pit_laps=s.pit_laps)
        for s in req.strategies
    ]
    summary = compare_strategies(
        plans,
        SimulationConfig(
            total_laps=total_laps,
            n_simulations=req.n_simulations,
            seed=req.seed,
            sc_scenario=SafetyCarScenario(
                mode=req.sc_mode,
                sc_probability=req.sc_probability,
                fixed_lap=req.fixed_lap,
            ),
            pit_config=pit_cfg,
            compound_profiles=profiles,
        ),
    )
    return summary.model_dump()


@router.post("/ai/ask")
def ask_race_engineer(
    req: AIRaceEngineerRequest,
    engineer: AIRaceEngineer = Depends(get_ai_engineer),
) -> dict[str, Any]:
    """Ask AI Race Engineer 2.0 a tool-grounded Formula 1 question."""
    resp = engineer.ask(
        req.question,
        season=req.season,
        round_=req.round_,
        default_drivers=req.default_drivers,
    )
    return resp.model_dump()

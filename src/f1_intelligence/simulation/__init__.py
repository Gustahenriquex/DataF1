"""Counterfactual Monte Carlo race strategy simulation package."""

from f1_intelligence.simulation.calibration import (
    backtest_historical_race,
    calibrate_race_simulation_inputs,
)
from f1_intelligence.simulation.engine import (
    compare_strategies,
    run_pit_lap_sensitivity,
    simulate_strategy,
)
from f1_intelligence.simulation.models import (
    BacktestResult,
    PitStopLossConfig,
    SafetyCarScenario,
    SimulationConfig,
    StrategyComparisonSummary,
    StrategyPlan,
    StrategySimulationResult,
    TyreCompoundProfile,
)

__all__ = [
    "BacktestResult",
    "PitStopLossConfig",
    "SafetyCarScenario",
    "SimulationConfig",
    "StrategyComparisonSummary",
    "StrategyPlan",
    "StrategySimulationResult",
    "TyreCompoundProfile",
    "backtest_historical_race",
    "calibrate_race_simulation_inputs",
    "compare_strategies",
    "run_pit_lap_sensitivity",
    "simulate_strategy",
]

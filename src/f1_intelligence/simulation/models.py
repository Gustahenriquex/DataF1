"""Typed domain models for counterfactual Monte Carlo race strategy simulation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class TyreCompoundProfile(BaseModel):
    """Fuel-corrected pace, linear degradation slope, and lap-to-lap uncertainty."""

    compound: str
    base_pace_s: float = Field(gt=0)
    deg_slope_s_per_lap: float = Field(default=0.06, ge=0.0)
    lap_noise_std_s: float = Field(default=0.35, ge=0.0)
    deg_uncertainty_std_s: float = Field(default=0.015, ge=0.0)


class PitStopLossConfig(BaseModel):
    """Pit-lane time loss distributions under green flag, SC, and VSC."""

    green_pit_loss_s: float = Field(default=21.5, ge=5.0)
    green_pit_std_s: float = Field(default=0.8, ge=0.0)
    sc_pit_loss_s: float = Field(default=11.5, ge=2.0)
    vsc_pit_loss_s: float = Field(default=13.5, ge=2.0)
    sc_pit_std_s: float = Field(default=1.0, ge=0.0)


class SafetyCarScenario(BaseModel):
    """Safety Car / Virtual Safety Car scenario configuration."""

    mode: Literal["none", "probabilistic", "fixed_sc", "fixed_vsc"] = "probabilistic"
    sc_probability: float = Field(default=0.35, ge=0.0, le=1.0)
    vsc_probability: float = Field(default=0.25, ge=0.0, le=1.0)
    fixed_lap: int | None = Field(default=None, ge=1)
    duration_laps: int = Field(default=3, ge=1, le=15)
    sc_pace_multiplier: float = Field(default=1.35, ge=1.0)
    vsc_pace_multiplier: float = Field(default=1.25, ge=1.0)


class StrategyPlan(BaseModel):
    """A stint-by-stint pit strategy plan for a race."""

    name: str
    compounds: list[str] = Field(min_length=1)
    pit_laps: list[int] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_stints(self) -> StrategyPlan:
        if len(self.compounds) != len(self.pit_laps) + 1:
            raise ValueError("`compounds` must have exactly `len(pit_laps) + 1` entries.")
        if any(a >= b for a, b in zip(self.pit_laps, self.pit_laps[1:], strict=False)):
            raise ValueError("`pit_laps` must be strictly increasing.")
        return self


class SimulationConfig(BaseModel):
    """Complete configuration for a reproducible Monte Carlo strategy run."""

    total_laps: int = Field(ge=5, le=100)
    fuel_correction_s_per_lap: float = Field(default=0.055, ge=0.0)
    n_simulations: int = Field(default=500, ge=10, le=10000)
    seed: int = 42
    sc_scenario: SafetyCarScenario = Field(default_factory=SafetyCarScenario)
    pit_config: PitStopLossConfig = Field(default_factory=PitStopLossConfig)
    compound_profiles: dict[str, TyreCompoundProfile]


class StrategySimulationResult(BaseModel):
    """Aggregated Monte Carlo race-time distribution for a single strategy."""

    strategy_name: str
    compounds: list[str]
    pit_laps: list[int]
    n_simulations: int
    mean_total_time_s: float
    median_total_time_s: float
    std_total_time_s: float
    p05_time_s: float
    p95_time_s: float
    mean_pit_loss_s: float
    sc_triggered_rate: float
    simulated_times_s: list[float]


class StrategyComparisonSummary(BaseModel):
    """Side-by-side comparison of candidate strategies under common random numbers."""

    strategies: list[StrategySimulationResult]
    recommended_strategy: str
    win_probabilities: dict[str, float]
    delta_to_best_s: dict[str, float]
    methodology_note: str


class BacktestResult(BaseModel):
    """Historical race backtest comparing simulated distribution vs observed race time."""

    driver: str
    actual_compounds: list[str]
    actual_pit_laps: list[int]
    observed_total_time_s: float
    simulated_median_time_s: float
    simulated_p05_time_s: float
    simulated_p95_time_s: float
    absolute_error_s: float
    relative_error_pct: float
    within_90pct_interval: bool
    calibration_source_note: str

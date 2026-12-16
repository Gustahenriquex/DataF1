"""Pydantic request and response schemas for the FastAPI layer."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Service health check payload."""

    status: str
    env: str
    database_connected: bool


class LapTimePredictRequest(BaseModel):
    """Request body for Model A lap-time inference."""

    compound: str = "MEDIUM"
    tyre_age: float = Field(default=10.0, ge=0.0)
    race_phase: float = Field(default=0.5, ge=0.0, le=1.0)
    circuit_id: str = "albert_park"
    grid: int = Field(default=10, ge=1, le=24)


class StrategyPlanInput(BaseModel):
    """Single pit-strategy specification for API simulation."""

    name: str
    compounds: list[str] = Field(min_length=1)
    pit_laps: list[int] = Field(default_factory=list)


class StrategySimulateRequest(BaseModel):
    """Request body for counterfactual Monte Carlo race strategy simulation."""

    season: int = Field(ge=1950, le=2100)
    round_: int = Field(ge=1, le=30, alias="round")
    strategies: list[StrategyPlanInput] = Field(min_length=1)
    sc_mode: Literal["none", "probabilistic", "fixed_sc", "fixed_vsc"] = "probabilistic"
    sc_probability: float = Field(default=0.35, ge=0.0, le=1.0)
    fixed_lap: int | None = Field(default=None, ge=1)
    n_simulations: int = Field(default=300, ge=10, le=5000)
    seed: int = 42


class AIRaceEngineerRequest(BaseModel):
    """Request body for grounded AI Race Engineer queries."""

    question: str = Field(min_length=3, max_length=1000)
    season: int | None = Field(default=None, ge=1950, le=2100)
    round_: int | None = Field(default=None, ge=1, le=30, alias="round")
    default_drivers: list[str] | None = None

"""Eight typed, validated analytical tools for AI Race Engineer 2.0."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from f1_intelligence.analytics import (
    DEFAULT_FUEL_CORRECTION_S_PER_LAP,
    analyze_pit_stops,
    analyze_tyre_degradation,
    compare_driver_telemetry,
    compare_drivers,
)
from f1_intelligence.config.settings import Settings
from f1_intelligence.exceptions import DataNotFoundError, ModelNotAvailableError
from f1_intelligence.ingestion import load_telemetry_sample
from f1_intelligence.ml import MLInferenceService
from f1_intelligence.services import WarehouseService
from f1_intelligence.simulation import (
    SafetyCarScenario,
    SimulationConfig,
    StrategyPlan,
    calibrate_race_simulation_inputs,
    compare_strategies,
)


class ToolExecutionRecord(BaseModel):
    """Auditable record of a single analytical tool invocation."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: str = "ok"
    result: dict[str, Any] = Field(default_factory=dict)


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "get_race_results",
        "description": "Get classified official race results for a given season and round.",
        "parameters": {"season": "int", "round_": "int"},
    },
    {
        "name": "get_driver_race_pace",
        "description": "Compare clean-lap race pace, consistency (IQR), and sectors for drivers.",
        "parameters": {"season": "int", "round_": "int", "drivers": "list[str]"},
    },
    {
        "name": "compare_driver_stints",
        "description": "Compare tyre stints, compounds, and stint lengths for drivers in a race.",
        "parameters": {"season": "int", "round_": "int", "drivers": "list[str] | None"},
    },
    {
        "name": "analyze_tyre_degradation",
        "description": "Estimate fuel-corrected tyre degradation slopes per compound and stint.",
        "parameters": {
            "season": "int",
            "round_": "int",
            "fuel_correction_s_per_lap": "float",
        },
    },
    {
        "name": "calculate_pit_loss",
        "description": "Calculate green-flag vs Safety Car/VSC pit-lane time loss for a race.",
        "parameters": {"season": "int", "round_": "int"},
    },
    {
        "name": "get_driver_telemetry",
        "description": "Compare on-demand FastF1 car telemetry channels between two drivers.",
        "parameters": {
            "season": "int",
            "round_": "int",
            "driver_a": "str",
            "driver_b": "str",
            "session_type": "str",
        },
    },
    {
        "name": "predict_lap_time",
        "description": "Predict clean lap time with 90% residual interval using trained Model A.",
        "parameters": {
            "compound": "str",
            "tyre_age": "float",
            "race_phase": "float",
            "circuit_id": "str",
            "grid": "int",
        },
    },
    {
        "name": "simulate_race_strategy",
        "description": "Run counterfactual Monte Carlo comparison between two pit strategies.",
        "parameters": {
            "season": "int",
            "round_": "int",
            "strategy_a_compounds": "list[str]",
            "strategy_a_pit_laps": "list[int]",
            "strategy_b_compounds": "list[str]",
            "strategy_b_pit_laps": "list[int]",
            "sc_mode": "str",
            "sc_probability": "float",
            "n_simulations": "int",
            "seed": "int",
        },
    },
]


class RaceEngineerToolkit:
    """Executes typed analytical tools backed by WarehouseService, ML, and Simulation."""

    def __init__(
        self,
        service: WarehouseService,
        settings: Settings,
        ml_service: MLInferenceService | None = None,
    ) -> None:
        self._service = service
        self._settings = settings
        self._ml = ml_service or MLInferenceService.from_settings(settings)

    def dispatch(self, tool_name: str, arguments: dict[str, Any]) -> ToolExecutionRecord:
        """Invoke a named tool and return a structured `ToolExecutionRecord`."""
        handlers: dict[str, Callable[..., dict[str, Any]]] = {
            "get_race_results": self.get_race_results,
            "get_driver_race_pace": self.get_driver_race_pace,
            "compare_driver_stints": self.compare_driver_stints,
            "analyze_tyre_degradation": self.analyze_tyre_degradation,
            "calculate_pit_loss": self.calculate_pit_loss,
            "get_driver_telemetry": self.get_driver_telemetry,
            "predict_lap_time": self.predict_lap_time,
            "simulate_race_strategy": self.simulate_race_strategy,
        }
        if tool_name not in handlers:
            return ToolExecutionRecord(
                tool_name=tool_name,
                arguments=arguments,
                status="error",
                result={"error": f"Unknown tool '{tool_name}'."},
            )
        try:
            payload = handlers[tool_name](**arguments)
            status = str(payload.get("status", "ok"))
            return ToolExecutionRecord(
                tool_name=tool_name, arguments=arguments, status=status, result=payload
            )
        except (DataNotFoundError, ModelNotAvailableError) as exc:
            return ToolExecutionRecord(
                tool_name=tool_name,
                arguments=arguments,
                status="unavailable",
                result={"error": exc.message},
            )
        except Exception as exc:
            return ToolExecutionRecord(
                tool_name=tool_name,
                arguments=arguments,
                status="error",
                result={"error": str(exc)},
            )

    def get_race_results(self, *, season: int, round_: int) -> dict[str, Any]:
        """Tool 1: Official classified race results."""
        rows = self._service.get_race_results(season=season, round_=round_)
        top = [
            {
                "position": r.position,
                "driver_code": r.driver_code,
                "driver_name": r.driver_name,
                "constructor": r.constructor_name,
                "grid": r.grid,
                "points": r.points,
                "status": r.status,
            }
            for r in rows[:10]
        ]
        return {"season": season, "round": round_, "total_classified": len(rows), "top_10": top}

    def get_driver_race_pace(
        self, *, season: int, round_: int, drivers: list[str]
    ) -> dict[str, Any]:
        """Tool 2: Clean-lap race pace & consistency comparison."""
        laps = self._service.get_laps_frame(season=season, round_=round_)
        if laps.empty:
            raise DataNotFoundError(f"No FastF1 laps found for {season} R{round_}.")
        results = [r.model_dump() for r in self._service.get_race_results(season, round_)]
        import pandas as pd

        available = sorted(laps["driver"].dropna().unique().tolist())
        picked = [d.upper() for d in drivers if d.upper() in available] or available[:2]
        metrics = compare_drivers(laps, picked, results_df=pd.DataFrame(results))
        return {
            "season": season,
            "round": round_,
            "drivers": [
                {
                    "driver": m.driver,
                    "team": m.team,
                    "clean_laps": m.clean_laps,
                    "median_lap_s": round(m.median_lap_s, 3),
                    "iqr_lap_s": round(m.iqr_lap_s, 3),
                    "fastest_lap_s": round(m.fastest_lap_s, 3),
                    "positions_gained": m.positions_gained,
                }
                for m in metrics
            ],
        }

    def compare_driver_stints(
        self, *, season: int, round_: int, drivers: list[str] | None = None
    ) -> dict[str, Any]:
        """Tool 3: Stint-by-stint compound and lap-range comparison."""
        stints = self._service.get_stints(season=season, round_=round_)
        if not stints:
            raise DataNotFoundError(f"No stint records found for {season} R{round_}.")
        target = {d.upper() for d in drivers} if drivers else None
        filtered = [
            {
                "driver": s.driver,
                "stint": s.stint,
                "compound": s.compound,
                "start_lap": s.start_lap,
                "end_lap": s.end_lap,
                "lap_count": s.lap_count,
                "mean_lap_s": round(s.mean_lap_s, 3) if s.mean_lap_s else None,
            }
            for s in stints
            if target is None or s.driver.upper() in target
        ]
        return {"season": season, "round": round_, "stints": filtered[:24]}

    def analyze_tyre_degradation(
        self,
        *,
        season: int,
        round_: int,
        fuel_correction_s_per_lap: float = DEFAULT_FUEL_CORRECTION_S_PER_LAP,
    ) -> dict[str, Any]:
        """Tool 4: Fuel-corrected compound degradation estimates."""
        laps = self._service.get_laps_frame(season=season, round_=round_)
        if laps.empty:
            raise DataNotFoundError(f"No FastF1 laps found for {season} R{round_}.")
        _, comp_est, _ = analyze_tyre_degradation(
            laps, fuel_correction_s_per_lap=fuel_correction_s_per_lap
        )
        return {
            "season": season,
            "round": round_,
            "fuel_correction_s_per_lap": fuel_correction_s_per_lap,
            "compounds": [
                {
                    "compound": c.compound,
                    "n_stints": c.n_stints,
                    "n_clean_laps": c.n_clean_laps,
                    "median_clean_lap_s": round(c.median_clean_lap_s, 3),
                    "estimated_deg_s_per_lap": (
                        round(c.estimated_deg_s_per_lap, 4)
                        if c.estimated_deg_s_per_lap is not None
                        else None
                    ),
                }
                for c in comp_est
            ],
        }

    def calculate_pit_loss(self, *, season: int, round_: int) -> dict[str, Any]:
        """Tool 5: Green vs SC/VSC pit-lane time loss summary."""
        laps = self._service.get_laps_frame(season=season, round_=round_)
        if laps.empty:
            raise DataNotFoundError(f"No FastF1 laps found for {season} R{round_}.")
        summary = analyze_pit_stops(laps)
        return {
            "season": season,
            "round": round_,
            "total_pit_stops": summary.total_pit_stops,
            "green_pit_stops": summary.green_pit_stops,
            "sc_vsc_pit_stops": summary.sc_vsc_pit_stops,
            "median_green_loss_s": (
                round(summary.median_green_loss_s, 2)
                if summary.median_green_loss_s is not None
                else None
            ),
            "median_sc_vsc_loss_s": (
                round(summary.median_sc_vsc_loss_s, 2)
                if summary.median_sc_vsc_loss_s is not None
                else None
            ),
        }

    def get_driver_telemetry(
        self,
        *,
        season: int,
        round_: int,
        driver_a: str,
        driver_b: str,
        session_type: str = "R",
    ) -> dict[str, Any]:
        """Tool 6: On-demand FastF1 telemetry comparison."""
        tel_a = load_telemetry_sample(
            self._settings, season, round_, driver_a.upper(), session_type=session_type
        )
        tel_b = load_telemetry_sample(
            self._settings, season, round_, driver_b.upper(), session_type=session_type
        )
        comp = compare_driver_telemetry(
            tel_a, tel_b, driver_a=driver_a.upper(), driver_b=driver_b.upper()
        )
        return {
            "season": season,
            "round": round_,
            "session_type": session_type,
            "driver_a": comp.driver_a,
            "driver_b": comp.driver_b,
            "available_channels": comp.available_channels,
            "unavailable_channels": comp.unavailable_channels,
            "max_speed_a": comp.max_speed_a,
            "max_speed_b": comp.max_speed_b,
        }

    def predict_lap_time(
        self,
        *,
        compound: str,
        tyre_age: float,
        race_phase: float,
        circuit_id: str = "albert_park",
        grid: int = 10,
    ) -> dict[str, Any]:
        """Tool 7: ML Model A lap-time prediction with 90% empirical interval."""
        return self._ml.predict_lap_time(
            compound=compound.upper(),
            tyre_age=tyre_age,
            race_phase=race_phase,
            circuit_id=circuit_id,
            grid=grid,
        )

    def simulate_race_strategy(
        self,
        *,
        season: int,
        round_: int,
        strategy_a_compounds: list[str],
        strategy_a_pit_laps: list[int],
        strategy_b_compounds: list[str],
        strategy_b_pit_laps: list[int],
        sc_mode: str = "probabilistic",
        sc_probability: float = 0.35,
        n_simulations: int = 300,
        seed: int = 42,
    ) -> dict[str, Any]:
        """Tool 8: Counterfactual Monte Carlo race strategy comparison."""
        laps = self._service.get_laps_frame(season=season, round_=round_)
        if laps.empty:
            raise DataNotFoundError(f"No FastF1 laps found for {season} R{round_}.")
        profiles, pit_cfg, total_laps = calibrate_race_simulation_inputs(laps)
        plans = [
            StrategyPlan(
                name=f"Strategy A ({'->'.join(strategy_a_compounds)})",
                compounds=strategy_a_compounds,
                pit_laps=strategy_a_pit_laps,
            ),
            StrategyPlan(
                name=f"Strategy B ({'->'.join(strategy_b_compounds)})",
                compounds=strategy_b_compounds,
                pit_laps=strategy_b_pit_laps,
            ),
        ]
        summary = compare_strategies(
            plans,
            SimulationConfig(
                total_laps=total_laps,
                n_simulations=n_simulations,
                seed=seed,
                sc_scenario=SafetyCarScenario(mode=sc_mode, sc_probability=sc_probability),  # type: ignore[arg-type]
                pit_config=pit_cfg,
                compound_profiles=profiles,
            ),
        )
        return {
            "season": season,
            "round": round_,
            "total_laps": total_laps,
            "recommended_strategy": summary.recommended_strategy,
            "win_probabilities": {k: round(v, 3) for k, v in summary.win_probabilities.items()},
            "delta_to_best_s": {k: round(v, 2) for k, v in summary.delta_to_best_s.items()},
            "strategies": [
                {
                    "name": s.strategy_name,
                    "mean_total_time_s": round(s.mean_total_time_s, 2),
                    "p05_time_s": round(s.p05_time_s, 2),
                    "p95_time_s": round(s.p95_time_s, 2),
                    "mean_pit_loss_s": round(s.mean_pit_loss_s, 2),
                }
                for s in summary.strategies
            ],
        }

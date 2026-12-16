"""Model artifact inference service with explicit uncertainty intervals."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from f1_intelligence.config.settings import Settings
from f1_intelligence.exceptions import ModelNotAvailableError
from f1_intelligence.ml.training.trainers import FINISH_TIERS, _align_proba


class MLInferenceService:
    """Loads versioned ML artifacts and produces predictions with uncertainty bounds."""

    def __init__(self, model_dir: Path) -> None:
        self._model_dir = model_dir

    @classmethod
    def from_settings(cls, settings: Settings, *, version: str = "latest") -> MLInferenceService:
        """Bind inference service to `models_dir/<version>`."""
        return cls(settings.models_dir / version)

    def _load(self, name: str) -> dict[str, Any]:
        path = self._model_dir / f"{name}.joblib"
        if not path.exists():
            raise ModelNotAvailableError(
                f"Trained artifact '{path}' not found. Run `f1i train` first."
            )
        return joblib.load(path)

    def get_evaluation_report(self) -> dict[str, Any]:
        """Return persisted training & chronological evaluation report."""
        report_path = self._model_dir / "evaluation_report.json"
        if not report_path.exists():
            raise ModelNotAvailableError(
                f"Evaluation report '{report_path}' not found. Run `f1i train` first."
            )
        return json.loads(report_path.read_text(encoding="utf-8"))

    def predict_lap_time(
        self,
        *,
        compound: str,
        tyre_age: float,
        race_phase: float,
        circuit_id: str = "albert_park",
        era: str = "2022_2025_ground_effect",
        stint: int = 1,
        fresh_tyre: bool = True,
        grid: int = 10,
        circuit_prior_lap_s: float = 90.0,
        driver_prior_pace_offset_s: float = 0.0,
        race_total_laps: int = 58,
    ) -> dict[str, Any]:
        """Predict lap time in seconds with empirical 90% residual interval."""
        bundle = self._load("lap_time_predictor")
        meta = bundle["metadata"]
        laps_rem = max(0.0, (1.0 - float(race_phase)) * float(race_total_laps))
        row = pd.DataFrame(
            [
                {
                    "tyre_age": float(tyre_age),
                    "race_phase": float(race_phase),
                    "fuel_burn_proxy_laps_remaining": laps_rem,
                    "stint": int(stint),
                    "fresh_tyre_num": int(fresh_tyre),
                    "grid": int(grid),
                    "circuit_prior_lap_s": float(circuit_prior_lap_s),
                    "driver_prior_pace_offset_s": float(driver_prior_pace_offset_s),
                    "compound": compound.upper(),
                    "circuit_id": circuit_id,
                    "era": era,
                }
            ]
        )
        pred = float(bundle["model"].predict(row)[0])
        resid = meta.get("residuals", {})
        p05 = float(resid.get("p05_residual", -1.5))
        p95 = float(resid.get("p95_residual", 1.5))
        return {
            "predicted_lap_time_s": round(pred, 3),
            "ci_90_low_s": round(pred + p05, 3),
            "ci_90_high_s": round(pred + p95, 3),
            "model_candidate": meta["best_candidate"],
            "test_mae_s": round(meta["candidates"][meta["best_candidate"]]["mae"], 3),
            "test_rmse_s": round(meta["candidates"][meta["best_candidate"]]["rmse"], 3),
            "is_prediction": True,
        }

    def predict_tyre_degradation(
        self,
        *,
        compound: str,
        tyre_age: float,
        lap_in_stint: int,
        race_phase: float = 0.5,
        circuit_id: str = "albert_park",
        era: str = "2022_2025_ground_effect",
        stint: int = 1,
        fresh_tyre: bool = True,
        driver_prior_pace_offset_s: float = 0.0,
        race_total_laps: int = 58,
    ) -> dict[str, Any]:
        """Predict fuel-corrected degradation delta (seconds above stint start)."""
        bundle = self._load("tyre_degradation_predictor")
        meta = bundle["metadata"]
        laps_rem = max(0.0, (1.0 - float(race_phase)) * float(race_total_laps))
        row = pd.DataFrame(
            [
                {
                    "tyre_age": float(tyre_age),
                    "lap_in_stint": int(lap_in_stint),
                    "race_phase": float(race_phase),
                    "fuel_burn_proxy_laps_remaining": laps_rem,
                    "stint": int(stint),
                    "fresh_tyre_num": int(fresh_tyre),
                    "driver_prior_pace_offset_s": float(driver_prior_pace_offset_s),
                    "compound": compound.upper(),
                    "circuit_id": circuit_id,
                    "era": era,
                }
            ]
        )
        pred = float(bundle["model"].predict(row)[0])
        resid = meta.get("residuals", {})
        return {
            "predicted_deg_delta_s": round(pred, 3),
            "ci_90_low_s": round(pred + float(resid.get("p05_residual", -1.0)), 3),
            "ci_90_high_s": round(pred + float(resid.get("p95_residual", 1.0)), 3),
            "model_candidate": meta["best_candidate"],
            "test_mae_s": round(meta["candidates"][meta["best_candidate"]]["mae"], 3),
            "is_prediction": True,
        }

    def predict_finishing_position_probs(
        self,
        *,
        grid: int,
        driver_prior_avg_finish: float,
        driver_prior_points_avg: float,
        driver_prior_dnf_rate: float = 0.1,
        constructor_prior_points_avg: float = 10.0,
        circuit_id: str = "albert_park",
        constructor_id: str = "mclaren",
        era: str = "2022_2025_ground_effect",
    ) -> dict[str, Any]:
        """Predict finishing tier probabilities (`P1`, `P2_3`, `P4_10`, `P11_PLUS`)."""
        bundle = self._load("finishing_position_predictor")
        meta = bundle["metadata"]
        effective_grid = 20 if grid <= 0 else int(grid)
        row = pd.DataFrame(
            [
                {
                    "effective_grid": effective_grid,
                    "pit_lane_start": int(grid <= 0),
                    "driver_prior_avg_finish": float(driver_prior_avg_finish),
                    "driver_prior_points_avg": float(driver_prior_points_avg),
                    "driver_prior_dnf_rate": float(driver_prior_dnf_rate),
                    "constructor_prior_points_avg": float(constructor_prior_points_avg),
                    "circuit_id": circuit_id,
                    "constructor_id": constructor_id,
                    "era": era,
                }
            ]
        )
        probs = _align_proba(bundle["model"], row, FINISH_TIERS)[0]
        prob_map = {tier: round(float(p), 4) for tier, p in zip(FINISH_TIERS, probs, strict=True)}
        return {
            "probabilities": prob_map,
            "podium_probability": round(float(probs[0] + probs[1]), 4),
            "points_probability": round(float(probs[0] + probs[1] + probs[2]), 4),
            "most_likely_tier": FINISH_TIERS[int(np.argmax(probs))],
            "model_candidate": meta["best_candidate"],
            "is_prediction": True,
        }

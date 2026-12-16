"""End-to-end reproducible ML training, evaluation, and artifact persistence runner."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from f1_intelligence.config.settings import Settings
from f1_intelligence.features import (
    build_finishing_position_features,
    build_lap_time_features,
    build_tyre_degradation_features,
    load_local_raw_datasets,
)
from f1_intelligence.ml.training.trainers import (
    FINISH_TIERS,
    TrainedModelResult,
    train_finishing_position_models,
    train_lap_time_models,
    train_tyre_degradation_models,
)

logger = logging.getLogger(__name__)


def _serialize_result(res: TrainedModelResult) -> dict[str, Any]:
    return {
        "model_name": res.model_name,
        "best_candidate": res.best_candidate,
        "candidates": res.candidates,
        "residuals": res.residuals,
        "features_num": res.features_num,
        "features_cat": res.features_cat,
        "train_races": res.train_races,
        "test_races": res.test_races,
        "train_rows": res.train_rows,
        "test_rows": res.test_rows,
        "split_cutoff_key": res.split_cutoff_key,
    }


def run_training_pipeline(
    settings: Settings,
    *,
    results_df: pd.DataFrame | None = None,
    laps_df: pd.DataFrame | None = None,
    version_tag: str | None = None,
    random_state: int = 42,
) -> dict[str, Any]:
    """Train Models A, B, and C chronologically, persist artifacts, and save evaluation JSON."""
    if results_df is None or laps_df is None:
        raw_res, raw_laps = load_local_raw_datasets(settings)
        results_df = raw_res if results_df is None else results_df
        laps_df = raw_laps if laps_df is None else laps_df

    version = version_tag or datetime.now(UTC).strftime("v%Y%m%d_%H%M%S")
    version_dir = settings.models_dir / version
    latest_dir = settings.models_dir / "latest"
    version_dir.mkdir(parents=True, exist_ok=True)
    latest_dir.mkdir(parents=True, exist_ok=True)

    summary: dict[str, Any] = {
        "version": version,
        "trained_at_utc": datetime.now(UTC).isoformat(),
        "random_state": random_state,
        "classes_finishing_position": FINISH_TIERS,
        "models": {},
    }

    if not laps_df.empty:
        lap_feat = build_lap_time_features(laps_df, results_df=results_df)
        res_a = train_lap_time_models(lap_feat, random_state=random_state)
        _persist_artifact(version_dir, latest_dir, res_a)
        summary["models"]["lap_time"] = _serialize_result(res_a)

        deg_feat = build_tyre_degradation_features(laps_df, results_df=results_df)
        res_b = train_tyre_degradation_models(deg_feat, random_state=random_state)
        _persist_artifact(version_dir, latest_dir, res_b)
        summary["models"]["tyre_degradation"] = _serialize_result(res_b)

    if not results_df.empty:
        fin_feat = build_finishing_position_features(results_df)
        res_c = train_finishing_position_models(fin_feat, random_state=random_state)
        _persist_artifact(version_dir, latest_dir, res_c)
        summary["models"]["finishing_position"] = _serialize_result(res_c)

    for target_dir in (version_dir, latest_dir):
        (target_dir / "evaluation_report.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )

    logger.info("ml training finished", extra={"version": version, "dir": str(version_dir)})
    return summary


def _persist_artifact(version_dir: Path, latest_dir: Path, res: TrainedModelResult) -> None:
    payload = {
        "model": res.best_estimator,
        "metadata": _serialize_result(res),
    }
    filename = f"{res.model_name}.joblib"
    joblib.dump(payload, version_dir / filename)
    joblib.dump(payload, latest_dir / filename)

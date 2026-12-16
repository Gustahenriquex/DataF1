"""Trainers for Model A (Lap Time), Model B (Tyre Degradation), and Model C (Finish Tier)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    GradientBoostingClassifier,
    GradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from f1_intelligence.ml.evaluation.metrics import (
    per_group_regression_metrics,
    probabilistic_metrics,
    regression_metrics,
    residual_diagnostics,
)
from f1_intelligence.ml.training.splits import chronological_race_split

FINISH_TIERS = ["P1", "P2_3", "P4_10", "P11_PLUS"]

LAP_NUM_FEATURES = [
    "tyre_age",
    "race_phase",
    "fuel_burn_proxy_laps_remaining",
    "stint",
    "fresh_tyre_num",
    "grid",
    "circuit_prior_lap_s",
    "driver_prior_pace_offset_s",
]
LAP_CAT_FEATURES = ["compound", "circuit_id", "era"]

DEG_NUM_FEATURES = [
    "tyre_age",
    "lap_in_stint",
    "race_phase",
    "fuel_burn_proxy_laps_remaining",
    "stint",
    "fresh_tyre_num",
    "driver_prior_pace_offset_s",
]
DEG_CAT_FEATURES = ["compound", "circuit_id", "era"]

FINISH_NUM_FEATURES = [
    "effective_grid",
    "pit_lane_start",
    "driver_prior_avg_finish",
    "driver_prior_points_avg",
    "driver_prior_dnf_rate",
    "constructor_prior_points_avg",
]
FINISH_CAT_FEATURES = ["circuit_id", "constructor_id", "era"]


class HistoricalLapBaseline:
    """Zero-ML baseline predicting `circuit_prior_lap_s + driver_prior_pace_offset_s`."""

    def fit(self, _x: pd.DataFrame, _y: np.ndarray) -> HistoricalLapBaseline:
        """No fitting required; relies solely on prior-race averages."""
        return self

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        """Predict lap time from strictly pre-race historical baselines."""
        return x["circuit_prior_lap_s"].to_numpy(dtype=float) + x[
            "driver_prior_pace_offset_s"
        ].to_numpy(dtype=float)


class HistoricalDegBaseline:
    """Zero-ML baseline predicting mean degradation delta per compound from training data."""

    def __init__(self) -> None:
        self.compound_means: dict[str, float] = {}
        self.global_mean: float = 0.0

    def fit(self, x: pd.DataFrame, y: np.ndarray) -> HistoricalDegBaseline:
        """Estimate compound mean degradation delta on training set."""
        tmp = pd.DataFrame({"compound": x["compound"].astype(str), "y": y})
        self.compound_means = tmp.groupby("compound")["y"].mean().to_dict()
        self.global_mean = float(np.mean(y))
        return self

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        """Predict degradation delta using compound training means."""
        return np.array(
            [self.compound_means.get(str(c), self.global_mean) for c in x["compound"]],
            dtype=float,
        )


class GridPositionBaseline:
    """Empirical prior probability per grid tier from training races."""

    def __init__(self) -> None:
        self.classes_ = np.array(FINISH_TIERS)
        self.probs_by_tier: dict[str, np.ndarray] = {}
        self.default_probs: np.ndarray = np.full(len(FINISH_TIERS), 1.0 / len(FINISH_TIERS))

    @staticmethod
    def _grid_bucket(effective_grid: int) -> str:
        if effective_grid == 1:
            return "P1"
        if effective_grid <= 3:
            return "P2_3"
        if effective_grid <= 10:
            return "P4_10"
        return "P11_PLUS"

    def fit(self, x: pd.DataFrame, y: np.ndarray) -> GridPositionBaseline:
        """Compute empirical outcome distributions conditioned on starting grid tier."""
        buckets = [self._grid_bucket(int(g)) for g in x["effective_grid"]]
        df = pd.DataFrame({"bucket": buckets, "target": y})
        counts = df.groupby("bucket")["target"].value_counts().unstack(fill_value=0)
        for tier in FINISH_TIERS:
            if tier not in counts.columns:
                counts[tier] = 0
        counts = counts[FINISH_TIERS]
        for bucket, row in counts.iterrows():
            vec = row.to_numpy(dtype=float) + 0.5  # Laplace smoothing
            self.probs_by_tier[str(bucket)] = vec / vec.sum()
        global_vec = (
            df["target"].value_counts().reindex(FINISH_TIERS, fill_value=0).to_numpy(float) + 0.5
        )
        self.default_probs = global_vec / global_vec.sum()
        return self

    def predict_proba(self, x: pd.DataFrame) -> np.ndarray:
        """Return calibrated grid-based probability matrix."""
        rows = [
            self.probs_by_tier.get(self._grid_bucket(int(g)), self.default_probs)
            for g in x["effective_grid"]
        ]
        return np.vstack(rows)


def _preprocessor(num_cols: list[str], cat_cols: list[str]) -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            (
                "num",
                Pipeline(
                    [("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]
                ),
                num_cols,
            ),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                cat_cols,
            ),
        ]
    )


@dataclass
class TrainedModelResult:
    """Container for a trained model family, candidate metrics, and best estimator."""

    model_name: str
    best_candidate: str
    candidates: dict[str, dict[str, Any]]
    best_estimator: Any
    residuals: dict[str, float]
    features_num: list[str]
    features_cat: list[str]
    train_races: int
    test_races: int
    train_rows: int
    test_rows: int
    split_cutoff_key: int


def train_lap_time_models(
    df: pd.DataFrame, *, random_state: int = 42, test_fraction: float = 0.25
) -> TrainedModelResult:
    """Train and evaluate Model A (Lap Time Prediction) on chronological race split."""
    train_df, test_df = chronological_race_split(df, test_fraction=test_fraction)
    x_train = train_df[LAP_NUM_FEATURES + LAP_CAT_FEATURES]
    y_train = train_df["lap_time_s"].to_numpy(dtype=float)
    x_test = test_df[LAP_NUM_FEATURES + LAP_CAT_FEATURES]
    y_test = test_df["lap_time_s"].to_numpy(dtype=float)

    candidates: dict[str, Any] = {
        "historical_baseline": HistoricalLapBaseline(),
        "linear_regression": Pipeline(
            [
                ("prep", _preprocessor(LAP_NUM_FEATURES, LAP_CAT_FEATURES)),
                ("est", LinearRegression()),
            ]
        ),
        "random_forest": Pipeline(
            [
                ("prep", _preprocessor(LAP_NUM_FEATURES, LAP_CAT_FEATURES)),
                (
                    "est",
                    RandomForestRegressor(
                        n_estimators=120,
                        max_depth=10,
                        min_samples_leaf=5,
                        random_state=random_state,
                        n_jobs=1,
                    ),
                ),
            ]
        ),
        "gradient_boosting": Pipeline(
            [
                ("prep", _preprocessor(LAP_NUM_FEATURES, LAP_CAT_FEATURES)),
                (
                    "est",
                    GradientBoostingRegressor(
                        n_estimators=120, max_depth=4, learning_rate=0.06, random_state=random_state
                    ),
                ),
            ]
        ),
    }

    report: dict[str, dict[str, Any]] = {}
    fitted: dict[str, Any] = {}
    preds_map: dict[str, np.ndarray] = {}
    for name, est in candidates.items():
        est.fit(x_train, y_train)
        preds = est.predict(x_test)
        metrics = regression_metrics(y_test, preds)
        metrics["per_compound"] = per_group_regression_metrics(
            test_df["compound"].to_numpy(), y_test, preds
        )
        report[name] = metrics
        fitted[name] = est
        preds_map[name] = preds

    best_name = min(report, key=lambda k: report[k]["rmse"])
    resid = residual_diagnostics(y_test, preds_map[best_name])
    return TrainedModelResult(
        model_name="lap_time_predictor",
        best_candidate=best_name,
        candidates=report,
        best_estimator=fitted[best_name],
        residuals=resid,
        features_num=LAP_NUM_FEATURES,
        features_cat=LAP_CAT_FEATURES,
        train_races=int(train_df["race_order_key"].nunique()),
        test_races=int(test_df["race_order_key"].nunique()),
        train_rows=len(train_df),
        test_rows=len(test_df),
        split_cutoff_key=int(test_df["race_order_key"].min()),
    )


def train_tyre_degradation_models(
    df: pd.DataFrame, *, random_state: int = 42, test_fraction: float = 0.25
) -> TrainedModelResult:
    """Train and evaluate Model B (Tyre Degradation Delta) on chronological race split."""
    train_df, test_df = chronological_race_split(df, test_fraction=test_fraction)
    x_train = train_df[DEG_NUM_FEATURES + DEG_CAT_FEATURES]
    y_train = train_df["deg_delta_s"].to_numpy(dtype=float)
    x_test = test_df[DEG_NUM_FEATURES + DEG_CAT_FEATURES]
    y_test = test_df["deg_delta_s"].to_numpy(dtype=float)

    candidates: dict[str, Any] = {
        "historical_baseline": HistoricalDegBaseline(),
        "linear_regression": Pipeline(
            [
                ("prep", _preprocessor(DEG_NUM_FEATURES, DEG_CAT_FEATURES)),
                ("est", LinearRegression()),
            ]
        ),
        "random_forest": Pipeline(
            [
                ("prep", _preprocessor(DEG_NUM_FEATURES, DEG_CAT_FEATURES)),
                (
                    "est",
                    RandomForestRegressor(
                        n_estimators=120,
                        max_depth=8,
                        min_samples_leaf=5,
                        random_state=random_state,
                        n_jobs=1,
                    ),
                ),
            ]
        ),
        "gradient_boosting": Pipeline(
            [
                ("prep", _preprocessor(DEG_NUM_FEATURES, DEG_CAT_FEATURES)),
                (
                    "est",
                    GradientBoostingRegressor(
                        n_estimators=120, max_depth=3, learning_rate=0.05, random_state=random_state
                    ),
                ),
            ]
        ),
    }

    report: dict[str, dict[str, Any]] = {}
    fitted: dict[str, Any] = {}
    preds_map: dict[str, np.ndarray] = {}
    for name, est in candidates.items():
        est.fit(x_train, y_train)
        preds = est.predict(x_test)
        metrics = regression_metrics(y_test, preds)
        metrics["per_compound"] = per_group_regression_metrics(
            test_df["compound"].to_numpy(), y_test, preds
        )
        report[name] = metrics
        fitted[name] = est
        preds_map[name] = preds

    best_name = min(report, key=lambda k: report[k]["rmse"])
    resid = residual_diagnostics(y_test, preds_map[best_name])
    return TrainedModelResult(
        model_name="tyre_degradation_predictor",
        best_candidate=best_name,
        candidates=report,
        best_estimator=fitted[best_name],
        residuals=resid,
        features_num=DEG_NUM_FEATURES,
        features_cat=DEG_CAT_FEATURES,
        train_races=int(train_df["race_order_key"].nunique()),
        test_races=int(test_df["race_order_key"].nunique()),
        train_rows=len(train_df),
        test_rows=len(test_df),
        split_cutoff_key=int(test_df["race_order_key"].min()),
    )


def _align_proba(est: Any, x: pd.DataFrame, classes: list[str]) -> np.ndarray:
    raw_proba = est.predict_proba(x)
    est_classes = list(est.classes_)
    out = np.zeros((len(x), len(classes)), dtype=float)
    for col_idx, cls in enumerate(classes):
        if cls in est_classes:
            out[:, col_idx] = raw_proba[:, est_classes.index(cls)]
    row_sums = out.sum(axis=1, keepdims=True)
    return np.where(row_sums > 0, out / np.maximum(row_sums, 1e-12), 1.0 / len(classes))


def train_finishing_position_models(
    df: pd.DataFrame, *, random_state: int = 42, test_fraction: float = 0.25
) -> TrainedModelResult:
    """Train and evaluate Model C (Finishing Position Probabilities) chronologically."""
    train_df, test_df = chronological_race_split(df, test_fraction=test_fraction)
    x_train = train_df[FINISH_NUM_FEATURES + FINISH_CAT_FEATURES]
    y_train = train_df["finish_tier"].to_numpy(dtype=str)
    x_test = test_df[FINISH_NUM_FEATURES + FINISH_CAT_FEATURES]
    y_test = test_df["finish_tier"].to_numpy(dtype=str)

    candidates: dict[str, Any] = {
        "grid_baseline": GridPositionBaseline(),
        "logistic_regression": Pipeline(
            [
                ("prep", _preprocessor(FINISH_NUM_FEATURES, FINISH_CAT_FEATURES)),
                ("est", LogisticRegression(max_iter=1000, random_state=random_state)),
            ]
        ),
        "random_forest": Pipeline(
            [
                ("prep", _preprocessor(FINISH_NUM_FEATURES, FINISH_CAT_FEATURES)),
                (
                    "est",
                    RandomForestClassifier(
                        n_estimators=150,
                        max_depth=8,
                        min_samples_leaf=5,
                        random_state=random_state,
                        n_jobs=1,
                    ),
                ),
            ]
        ),
        "gradient_boosting": Pipeline(
            [
                ("prep", _preprocessor(FINISH_NUM_FEATURES, FINISH_CAT_FEATURES)),
                (
                    "est",
                    GradientBoostingClassifier(
                        n_estimators=120, max_depth=3, learning_rate=0.05, random_state=random_state
                    ),
                ),
            ]
        ),
    }

    report: dict[str, dict[str, Any]] = {}
    fitted: dict[str, Any] = {}
    for name, est in candidates.items():
        est.fit(x_train, y_train)
        probs = _align_proba(est, x_test, FINISH_TIERS)
        report[name] = probabilistic_metrics(y_test, probs, FINISH_TIERS)
        fitted[name] = est

    best_name = min(report, key=lambda k: report[k]["log_loss"])
    return TrainedModelResult(
        model_name="finishing_position_predictor",
        best_candidate=best_name,
        candidates=report,
        best_estimator=fitted[best_name],
        residuals={},
        features_num=FINISH_NUM_FEATURES,
        features_cat=FINISH_CAT_FEATURES,
        train_races=int(train_df["race_order_key"].nunique()),
        test_races=int(test_df["race_order_key"].nunique()),
        train_rows=len(train_df),
        test_rows=len(test_df),
        split_cutoff_key=int(test_df["race_order_key"].min()),
    )

"""Model evaluation metrics, residual diagnostics, and uncertainty quantiles."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    log_loss,
    mean_absolute_error,
    r2_score,
    root_mean_squared_error,
)


def regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Compute MAE, RMSE, and R^2 for regression models."""
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(root_mean_squared_error(y_true, y_pred)),
        "r2": float(r2_score(y_true, y_pred)),
    }


def residual_diagnostics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Compute empirical residual bias, std, and 90% error interval quantiles."""
    resid = np.asarray(y_true, dtype=float) - np.asarray(y_pred, dtype=float)
    return {
        "mean_residual": float(np.mean(resid)),
        "std_residual": float(np.std(resid, ddof=1)) if len(resid) > 1 else 0.0,
        "p05_residual": float(np.percentile(resid, 5)),
        "p50_residual": float(np.percentile(resid, 50)),
        "p95_residual": float(np.percentile(resid, 95)),
        "abs_p90_error": float(np.percentile(np.abs(resid), 90)),
    }


def multiclass_brier_score(y_true: np.ndarray, y_prob: np.ndarray, classes: list[str]) -> float:
    """Compute multiclass Brier score: mean sum_k (p_ik - y_ik)^2."""
    class_to_idx = {c: idx for idx, c in enumerate(classes)}
    one_hot = np.zeros_like(y_prob, dtype=float)
    for row_idx, label in enumerate(y_true):
        if label in class_to_idx:
            one_hot[row_idx, class_to_idx[label]] = 1.0
    return float(np.mean(np.sum((y_prob - one_hot) ** 2, axis=1)))


def probabilistic_metrics(
    y_true: np.ndarray, y_prob: np.ndarray, classes: list[str]
) -> dict[str, float]:
    """Compute Log Loss, Multiclass Brier Score, and Accuracy."""
    clipped = np.clip(y_prob, 1e-6, 1.0 - 1e-6)
    clipped = clipped / clipped.sum(axis=1, keepdims=True)
    # sklearn log_loss expects lexicographically sorted labels matching column order
    sorted_idx = sorted(range(len(classes)), key=lambda i: classes[i])
    sorted_classes = [classes[i] for i in sorted_idx]
    sorted_probs = clipped[:, sorted_idx]
    y_pred_idx = np.argmax(clipped, axis=1)
    y_pred_labels = np.array([classes[i] for i in y_pred_idx])
    return {
        "log_loss": float(log_loss(y_true, sorted_probs, labels=sorted_classes)),
        "brier_score": multiclass_brier_score(y_true, clipped, classes),
        "accuracy": float(accuracy_score(y_true, y_pred_labels)),
    }


def per_group_regression_metrics(
    groups: np.ndarray, y_true: np.ndarray, y_pred: np.ndarray
) -> dict[str, dict[str, Any]]:
    """Compute MAE, RMSE, and count broken down by category (e.g. tyre compound)."""
    breakdown: dict[str, dict[str, Any]] = {}
    for grp in sorted(set(map(str, groups))):
        mask = np.asarray(groups, dtype=str) == grp
        if int(mask.sum()) == 0:
            continue
        breakdown[grp] = {
            "n": int(mask.sum()),
            "mae": float(mean_absolute_error(y_true[mask], y_pred[mask])),
            "rmse": float(root_mean_squared_error(y_true[mask], y_pred[mask])),
        }
    return breakdown

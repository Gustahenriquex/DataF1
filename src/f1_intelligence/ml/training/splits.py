"""Chronological train/test splitting and temporal leakage guards."""

from __future__ import annotations

import pandas as pd


def assert_temporal_integrity(
    train_df: pd.DataFrame, test_df: pd.DataFrame, *, key_col: str = "race_order_key"
) -> None:
    """Assert strictly that no training row occurs in the same or later race than any test row."""
    if train_df.empty or test_df.empty:
        raise ValueError("Train and test splits must both be non-empty.")
    max_train = int(train_df[key_col].max())
    min_test = int(test_df[key_col].min())
    if max_train >= min_test:
        raise AssertionError(
            f"Temporal leakage detected: max train {key_col}={max_train} >= min test {min_test}"
        )


def chronological_race_split(
    df: pd.DataFrame,
    *,
    test_fraction: float = 0.25,
    key_col: str = "race_order_key",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split DataFrame by unique chronological races so test races are strictly future."""
    if df.empty:
        raise ValueError("Cannot split an empty DataFrame.")
    ordered_keys = sorted(int(k) for k in df[key_col].unique())
    if len(ordered_keys) < 2:
        raise ValueError("Need at least 2 distinct races for a chronological split.")
    n_test = max(1, round(len(ordered_keys) * test_fraction))
    n_test = min(n_test, len(ordered_keys) - 1)
    cutoff_key = ordered_keys[-n_test]
    train_df = df[df[key_col] < cutoff_key].copy()
    test_df = df[df[key_col] >= cutoff_key].copy()
    assert_temporal_integrity(train_df, test_df, key_col=key_col)
    return train_df, test_df

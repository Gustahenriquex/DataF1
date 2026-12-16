"""ML pipeline tests: temporal split, leakage prevention, reproducibility, and inference."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from f1_intelligence.config import Settings
from f1_intelligence.exceptions import ModelNotAvailableError
from f1_intelligence.features import (
    build_finishing_position_features,
    build_lap_time_features,
    build_tyre_degradation_features,
)
from f1_intelligence.ml import MLInferenceService, run_training_pipeline
from f1_intelligence.ml.training.splits import assert_temporal_integrity, chronological_race_split


def _synthetic_multi_race_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(7)
    res_rows = []
    lap_rows = []
    drivers = [
        ("VER", "verstappen", "red_bull", "Red Bull"),
        ("NOR", "norris", "mclaren", "McLaren"),
        ("LEC", "leclerc", "ferrari", "Ferrari"),
        ("HAM", "hamilton", "mercedes", "Mercedes"),
    ]
    for season in (2023, 2024):
        for rnd in range(1, 5):
            circuit = f"circuit_{rnd}"
            base_circuit = 88.0 + rnd * 1.5
            for idx, (code, did, cid, cname) in enumerate(drivers):
                pos = ((idx + rnd) % len(drivers)) + 1
                res_rows.append(
                    {
                        "season": season,
                        "round": rnd,
                        "race_name": f"GP {rnd}",
                        "race_date": f"{season}-0{rnd}-15",
                        "circuit_id": circuit,
                        "circuit_name": circuit,
                        "country": "Test",
                        "driver_id": did,
                        "driver_code": code,
                        "driver_name": code,
                        "constructor_id": cid,
                        "constructor_name": cname,
                        "grid": idx + 1,
                        "position": pos,
                        "position_text": str(pos),
                        "points": float([25, 18, 15, 12][pos - 1]),
                        "laps": 15,
                        "status": "Finished",
                    }
                )
                for lap in range(1, 16):
                    stint = 1 if lap <= 8 else 2
                    tyre_life = lap if stint == 1 else lap - 8
                    compound = "MEDIUM" if stint == 1 else "HARD"
                    deg = 0.08 * tyre_life if compound == "MEDIUM" else 0.04 * tyre_life
                    t = base_circuit + 0.2 * idx + deg + 0.05 * (15 - lap) + rng.normal(0, 0.15)
                    lap_rows.append(
                        {
                            "season": season,
                            "round": rnd,
                            "event_name": f"GP {rnd}",
                            "driver": code,
                            "team": cname,
                            "lap_number": lap,
                            "lap_time_s": float(t),
                            "stint": stint,
                            "compound": compound,
                            "tyre_life": tyre_life,
                            "fresh_tyre": True,
                            "pit_in_time_s": None,
                            "pit_out_time_s": None,
                            "track_status": "1",
                            "deleted": False,
                            "is_accurate": True,
                            "is_clean": lap > 1,
                        }
                    )
    return pd.DataFrame(res_rows), pd.DataFrame(lap_rows)


def test_chronological_split_enforces_strict_temporal_order() -> None:
    res_df, laps_df = _synthetic_multi_race_data()
    lap_feat = build_lap_time_features(laps_df, results_df=res_df)
    train_df, test_df = chronological_race_split(lap_feat, test_fraction=0.25)
    assert_temporal_integrity(train_df, test_df)
    assert int(train_df["race_order_key"].max()) < int(test_df["race_order_key"].min())

    # Verify intentional leakage triggers AssertionError
    with pytest.raises(AssertionError, match="Temporal leakage"):
        assert_temporal_integrity(test_df, train_df)


def test_prior_features_never_use_future_race_targets() -> None:
    res_df, laps_df = _synthetic_multi_race_data()
    # Mutate final race lap times massively; earlier races' features must remain unchanged.
    lap_feat_orig = build_lap_time_features(laps_df, results_df=res_df)
    laps_mut = laps_df.copy()
    laps_mut.loc[(laps_mut["season"] == 2024) & (laps_mut["round"] == 4), "lap_time_s"] += 50.0
    lap_feat_mut = build_lap_time_features(laps_mut, results_df=res_df)

    early_mask = lap_feat_orig["race_order_key"] < 202404
    pd.testing.assert_frame_equal(
        lap_feat_orig.loc[early_mask, ["circuit_prior_lap_s", "driver_prior_pace_offset_s"]],
        lap_feat_mut.loc[early_mask, ["circuit_prior_lap_s", "driver_prior_pace_offset_s"]],
    )

    deg_df = build_tyre_degradation_features(laps_df, results_df=res_df)
    assert (deg_df["lap_in_stint"] > 1).all()
    fin_df = build_finishing_position_features(res_df)
    assert set(fin_df["finish_tier"].unique()).issubset({"P1", "P2_3", "P4_10", "P11_PLUS"})


def test_training_pipeline_is_reproducible_and_inference_works(settings: Settings) -> None:
    res_df, laps_df = _synthetic_multi_race_data()
    s1 = settings.model_copy(update={"models_dir": settings.data_dir / "m1"})
    s2 = settings.model_copy(update={"models_dir": settings.data_dir / "m2"})

    rep1 = run_training_pipeline(
        s1, results_df=res_df, laps_df=laps_df, version_tag="v1", random_state=42
    )
    rep2 = run_training_pipeline(
        s2, results_df=res_df, laps_df=laps_df, version_tag="v1", random_state=42
    )
    assert rep1["models"]["lap_time"]["candidates"] == rep2["models"]["lap_time"]["candidates"]
    assert (
        rep1["models"]["finishing_position"]["candidates"]
        == rep2["models"]["finishing_position"]["candidates"]
    )

    svc = MLInferenceService.from_settings(s1)
    lap_pred = svc.predict_lap_time(compound="MEDIUM", tyre_age=10, race_phase=0.5)
    assert lap_pred["ci_90_low_s"] <= lap_pred["predicted_lap_time_s"] <= lap_pred["ci_90_high_s"]

    deg_pred = svc.predict_tyre_degradation(compound="MEDIUM", tyre_age=10, lap_in_stint=5)
    assert "predicted_deg_delta_s" in deg_pred

    fin_pred = svc.predict_finishing_position_probs(
        grid=1, driver_prior_avg_finish=2.0, driver_prior_points_avg=18.0
    )
    assert sum(fin_pred["probabilities"].values()) == pytest.approx(1.0, abs=1e-3)


def test_missing_model_artifacts_raise_explicit_error(settings: Settings) -> None:
    svc = MLInferenceService.from_settings(settings)
    with pytest.raises(ModelNotAvailableError):
        svc.predict_lap_time(compound="SOFT", tyre_age=5, race_phase=0.2)

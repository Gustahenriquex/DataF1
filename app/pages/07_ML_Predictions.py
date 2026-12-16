"""Page 07 — ML Predictions & Temporal Evaluation."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from app.components.charts import style_figure
from app.components.filters import render_global_sidebar
from app.components.theme import apply_cockpit_theme, render_page_header

from f1_intelligence.exceptions import ModelNotAvailableError
from f1_intelligence.ml import MLInferenceService

apply_cockpit_theme()
ctx = render_global_sidebar(require_laps=False)

render_page_header(
    "ML Predictions & Temporal Evaluation",
    "Chronologically evaluated models with explicit uncertainty intervals and baselines.",
    badges=[("MODEL PREDICTIONS", "warn"), ("CHRONOLOGICAL SPLIT", "ok")],
)

ml_svc = MLInferenceService.from_settings(ctx.settings)
try:
    report = ml_svc.get_evaluation_report()
except ModelNotAvailableError as exc:
    st.warning(
        f"No trained model artifacts found yet (`{exc.message}`). "
        "Run `uv run f1i train` to train and evaluate Models A, B, and C."
    )
    st.stop()

st.caption(
    f"Model Version: `{report['version']}` · Trained UTC: `{report['trained_at_utc']}` · "
    f"Seed: `{report['random_state']}`"
)

models_meta = report.get("models", {})
tab_eval, tab_lap, tab_deg, tab_finish = st.tabs(
    [
        "Chronological Benchmarks",
        "Predict Lap Time (Model A)",
        "Predict Tyre Degradation (Model B)",
        "Predict Finishing Tier (Model C)",
    ]
)

with tab_eval:
    for key, title in (
        ("lap_time", "Model A — Lap Time Prediction (MAE / RMSE / R²)"),
        ("tyre_degradation", "Model B — Tyre Degradation Delta (MAE / RMSE / R²)"),
        (
            "finishing_position",
            "Model C — Finishing Tier Probabilities (Log Loss / Brier / Accuracy)",
        ),
    ):
        info = models_meta.get(key)
        if not info:
            continue
        st.subheader(title)
        st.caption(
            f"Best candidate: **{info['best_candidate']}** · Train races: {info['train_races']} "
            f"({info['train_rows']} rows) · Test races: {info['test_races']} "
            f"({info['test_rows']} rows) · Cutoff race key: {info['split_cutoff_key']}"
        )
        rows = []
        for cand, metrics in info["candidates"].items():
            row = {"candidate": cand}
            for mk, mv in metrics.items():
                if not isinstance(mv, dict):
                    row[mk] = mv
            rows.append(row)
        st.dataframe(pd.DataFrame(rows).round(4), hide_index=True, use_container_width=True)

with tab_lap:
    st.subheader("Interactive Lap Time Prediction")
    c1, c2, c3, c4 = st.columns(4)
    comp = c1.selectbox("Compound", ["SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET"], index=1)
    tyre_age = c2.slider("Tyre Age (laps)", 1, 50, 10)
    race_phase = c3.slider("Race Phase", 0.05, 1.0, 0.50, 0.05)
    prior_base = c4.number_input("Circuit Prior Baseline (s)", 60.0, 140.0, 90.0, 0.5)
    out = ml_svc.predict_lap_time(
        compound=comp,
        tyre_age=tyre_age,
        race_phase=race_phase,
        circuit_prior_lap_s=prior_base,
    )
    m1, m2, m3 = st.columns(3)
    m1.metric("Predicted Lap Time", f"{out['predicted_lap_time_s']:.3f} s")
    m2.metric("90% Residual Interval", f"[{out['ci_90_low_s']:.2f}, {out['ci_90_high_s']:.2f}] s")
    m3.metric("Test MAE / RMSE", f"{out['test_mae_s']:.3f} / {out['test_rmse_s']:.3f} s")

with tab_deg:
    st.subheader("Interactive Tyre Degradation Delta Prediction")
    c1, c2, c3 = st.columns(3)
    d_comp = c1.selectbox("Tyre Compound", ["SOFT", "MEDIUM", "HARD"], index=1)
    d_age = c2.slider("Tyre Age", 2, 45, 12)
    d_lap = c3.slider("Lap in Stint", 2, 45, 12)
    deg_out = ml_svc.predict_tyre_degradation(compound=d_comp, tyre_age=d_age, lap_in_stint=d_lap)
    m1, m2 = st.columns(2)
    m1.metric("Predicted Fuel-Corrected Delta", f"{deg_out['predicted_deg_delta_s']:+.3f} s")
    m2.metric(
        "90% Uncertainty Interval",
        f"[{deg_out['ci_90_low_s']:+.2f}, {deg_out['ci_90_high_s']:+.2f}] s",
    )

with tab_finish:
    st.subheader("Pre-Race Finishing Tier Probabilities")
    c1, c2, c3 = st.columns(3)
    grid = c1.slider("Starting Grid Position", 1, 20, 4)
    prior_fin = c2.slider("Driver Prior Avg Finish", 1.0, 20.0, 5.5, 0.5)
    prior_pts = c3.slider("Driver Prior Avg Points", 0.0, 25.0, 10.0, 0.5)
    fin_out = ml_svc.predict_finishing_position_probs(
        grid=grid,
        driver_prior_avg_finish=prior_fin,
        driver_prior_points_avg=prior_pts,
    )
    prob_df = pd.DataFrame(
        [{"Tier": k, "Probability": v} for k, v in fin_out["probabilities"].items()]
    )
    fig_p = px.bar(
        prob_df,
        x="Tier",
        y="Probability",
        color="Tier",
        title=f"Predicted Finishing Probabilities (Podium: {fin_out['podium_probability']:.1%})",
    )
    st.plotly_chart(style_figure(fig_p, height=360), use_container_width=True)

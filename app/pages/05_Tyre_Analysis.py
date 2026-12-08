"""Page 05 — Tyre Analysis."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from app.components.charts import stint_timeline_chart, style_figure
from app.components.filters import render_global_sidebar
from app.components.theme import COMPOUND_COLORS, apply_cockpit_theme, render_page_header

from f1_intelligence.analytics import DEFAULT_FUEL_CORRECTION_S_PER_LAP, analyze_tyre_degradation

apply_cockpit_theme()
ctx = render_global_sidebar(require_laps=True)

if ctx.round_ is None or not ctx.has_lap_data:
    st.warning("Select a Grand Prix with FastF1 lap timing to inspect tyre analysis.")
    st.stop()

render_page_header(
    f"Tyre Analysis · R{ctx.round_:02d} {ctx.race_name} ({ctx.season})",
    "Separates observed clean-lap stint pace from estimated fuel-corrected degradation slopes.",
    badges=[("OBSERVED PACE", "ok"), ("ESTIMATED DEGRADATION", "warn")],
)

laps = ctx.service.get_laps_frame(season=ctx.season, round_=ctx.round_)
stints = pd.DataFrame(
    [r.model_dump() for r in ctx.service.get_stints(season=ctx.season, round_=ctx.round_)]
)
results = pd.DataFrame(
    [r.model_dump() for r in ctx.service.get_race_results(season=ctx.season, round_=ctx.round_)]
)

fuel_corr = st.slider(
    "Fuel-burn correction assumption (s/lap)",
    min_value=0.0,
    max_value=0.12,
    value=DEFAULT_FUEL_CORRECTION_S_PER_LAP,
    step=0.005,
    help="Adjusts later laps for unobserved fuel mass burn so tyre degradation is isolated.",
)

stint_est, comp_est, clean_laps = analyze_tyre_degradation(
    laps, fuel_correction_s_per_lap=fuel_corr
)

if comp_est:
    st.subheader("Estimated Compound Degradation (Model-Based)")
    comp_df = pd.DataFrame([c.__dict__ for c in comp_est])
    st.dataframe(
        comp_df[
            [
                "compound",
                "n_stints",
                "n_clean_laps",
                "median_clean_lap_s",
                "estimated_deg_s_per_lap",
                "ci_low_s_per_lap",
                "ci_high_s_per_lap",
            ]
        ].round(4),
        hide_index=True,
        use_container_width=True,
    )
    st.caption(comp_est[0].assumption_note)

if not clean_laps.empty:
    tab_obs, tab_deg = st.tabs(
        ["Observed Pace vs Tyre Age", "Estimated Fuel-Corrected Progression"]
    )
    with tab_obs:
        fig_obs = px.scatter(
            clean_laps,
            x="tyre_age",
            y="lap_time_s",
            color="compound",
            color_discrete_map=COMPOUND_COLORS,
            opacity=0.65,
            title="Observed Clean Lap Times vs Tyre Age",
            labels={"tyre_age": "Tyre Age (laps)", "lap_time_s": "Observed Lap Time (s)"},
            hover_data=["driver", "stint", "lap_number"],
        )
        st.plotly_chart(style_figure(fig_obs, height=430), use_container_width=True)
    with tab_deg:
        fig_deg = px.scatter(
            clean_laps,
            x="tyre_age",
            y="fuel_corrected_lap_s",
            color="compound",
            color_discrete_map=COMPOUND_COLORS,
            opacity=0.55,
            title=f"Estimated Fuel-Corrected Lap Times vs Tyre Age ({fuel_corr:.3f} s/lap adj.)",
            labels={
                "tyre_age": "Tyre Age (laps)",
                "fuel_corrected_lap_s": "Fuel-Corrected Lap Time (s)",
            },
            hover_data=["driver", "stint", "lap_number"],
        )
        for comp_name, grp in clean_laps.groupby("compound"):
            if len(grp) >= 3 and grp["tyre_age"].nunique() > 1:
                x_vals = grp["tyre_age"].to_numpy(dtype=float)
                y_vals = grp["fuel_corrected_lap_s"].to_numpy(dtype=float)
                m, b = pd.Series(y_vals).cov(pd.Series(x_vals)) / pd.Series(x_vals).var(), 0.0
                b = float(y_vals.mean() - m * x_vals.mean())
                x_line = [float(x_vals.min()), float(x_vals.max())]
                fig_deg.add_scatter(
                    x=x_line,
                    y=[m * x_line[0] + b, m * x_line[1] + b],
                    mode="lines",
                    name=f"{comp_name} trend",
                    line=dict(color=COMPOUND_COLORS.get(str(comp_name), "#9CA3AF"), dash="dash"),
                )
        st.plotly_chart(style_figure(fig_deg, height=430), use_container_width=True)

if stint_est:
    st.subheader("Per-Stint Observed vs Estimated Degradation")
    stint_deg_df = pd.DataFrame([s.__dict__ for s in stint_est])
    if ctx.selected_drivers:
        filtered = stint_deg_df[stint_deg_df["driver"].isin(ctx.selected_drivers)]
        if not filtered.empty:
            stint_deg_df = filtered
    st.dataframe(
        stint_deg_df[
            [
                "driver",
                "stint",
                "compound",
                "n_clean_laps",
                "observed_first_lap_s",
                "observed_last_lap_s",
                "observed_delta_s",
                "fuel_corrected_slope_s_per_lap",
                "r2",
            ]
        ].round(4),
        hide_index=True,
        use_container_width=True,
    )

if not stints.empty:
    order = results.sort_values("position")["driver_code"].dropna().tolist()
    st.plotly_chart(stint_timeline_chart(stints, driver_order=order), use_container_width=True)

"""Page 03 — Driver Comparison."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from app.components.charts import style_figure
from app.components.filters import render_global_sidebar
from app.components.theme import (
    COMPOUND_COLORS,
    apply_cockpit_theme,
    format_lap_time,
    render_page_header,
)

from f1_intelligence.analytics import compare_drivers, compute_lap_delta

apply_cockpit_theme()
ctx = render_global_sidebar(require_laps=True)

if ctx.round_ is None or not ctx.has_lap_data:
    st.warning("Select a Grand Prix with FastF1 lap timing to compare drivers.")
    st.stop()

render_page_header(
    f"Driver Comparison · R{ctx.round_:02d} {ctx.race_name} ({ctx.season})",
    "Head-to-head race pace, consistency, sector splits, stint breakdown, and position gains.",
    badges=[("OBSERVED LAPS", "ok"), ("CLEAN-LAP FILTERED", "ok")],
)

laps = ctx.service.get_laps_frame(season=ctx.season, round_=ctx.round_)
results = pd.DataFrame(
    [r.model_dump() for r in ctx.service.get_race_results(season=ctx.season, round_=ctx.round_)]
)
available_drivers = sorted(laps["driver"].dropna().unique().tolist())
default_pick = [d for d in ctx.selected_drivers if d in available_drivers]
if len(default_pick) < 2:
    default_pick = available_drivers[: min(2, len(available_drivers))]

picked = st.multiselect(
    "Select Drivers to Compare (2 or more)",
    available_drivers,
    default=default_pick,
)
if len(picked) < 2:
    st.info("Pick at least 2 drivers above to run the head-to-head comparison.")
    st.stop()

metrics = compare_drivers(laps, picked, results_df=results)
metrics_df = pd.DataFrame([m.__dict__ for m in metrics])

cols = st.columns(min(4, len(metrics)))
for idx, m in enumerate(metrics[:4]):
    cols[idx].metric(
        f"{m.driver} ({m.team or '—'})",
        format_lap_time(m.median_lap_s),
        f"IQR {m.iqr_lap_s:.3f}s · n={m.clean_laps}"
        if m.iqr_lap_s is not None
        else f"n={m.clean_laps}",
    )

st.subheader("Pace, Consistency & Sector Summary")
display_df = metrics_df.copy()
for col in ("avg_lap_s", "median_lap_s", "fastest_lap_s"):
    display_df[col] = display_df[col].apply(format_lap_time)
st.dataframe(display_df.round(3), hide_index=True, use_container_width=True)

clean_duel = laps[laps["driver"].isin(picked) & laps["is_clean"]]
c1, c2 = st.columns(2)
with c1:
    fig_box = px.box(
        clean_duel,
        x="driver",
        y="lap_time_s",
        color="compound",
        points="all",
        color_discrete_map=COMPOUND_COLORS,
        title="Clean Lap Distribution by Compound",
        labels={"lap_time_s": "Clean Lap Time (s)", "driver": ""},
    )
    st.plotly_chart(style_figure(fig_box, height=400), use_container_width=True)

with c2:
    delta_df = compute_lap_delta(laps, picked[0], picked[1], clean_only=True)
    if not delta_df.empty:
        fig_delta = px.line(
            delta_df,
            x="lap_number",
            y="cumulative_delta_s",
            markers=True,
            title=f"Cumulative Clean-Lap Gap ({picked[1]} - {picked[0]})",
            labels={"lap_number": "Lap", "cumulative_delta_s": "Cumulative Gap (s)"},
        )
        fig_delta.add_hline(y=0, line_dash="dash", line_color="#9CA3AF")
        st.plotly_chart(style_figure(fig_delta, height=400), use_container_width=True)
    else:
        st.info(f"No overlapping clean laps between {picked[0]} and {picked[1]}.")

st.subheader("Stint Performance Comparison")
stints = pd.DataFrame(
    [r.model_dump() for r in ctx.service.get_stints(season=ctx.season, round_=ctx.round_)]
)
if not stints.empty:
    st.dataframe(
        stints[stints["driver"].isin(picked)].sort_values(["driver", "stint"]),
        hide_index=True,
        use_container_width=True,
    )

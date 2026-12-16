"""Page 02 — Race Analysis."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from app.components.charts import lap_progression_chart, stint_timeline_chart, style_figure
from app.components.filters import render_global_sidebar
from app.components.theme import apply_cockpit_theme, format_lap_time, render_page_header

from f1_intelligence.analytics import analyze_pit_stops, extract_safety_car_laps

apply_cockpit_theme()
ctx = render_global_sidebar(require_laps=False)

if ctx.round_ is None:
    st.warning("No races found for this season.")
    st.stop()

badges = [
    ("RESULTS", "ok"),
    (
        "LAPS & STINTS" if ctx.has_lap_data else "NO FASTF1 LAPS",
        "ok" if ctx.has_lap_data else "warn",
    ),
]
render_page_header(
    f"Race Analysis · R{ctx.round_:02d} {ctx.race_name} ({ctx.season})",
    "Classification, position progression, lap-time evolution, stints, pit stops, and SC events.",
    badges=badges,
)

results = pd.DataFrame(
    [r.model_dump() for r in ctx.service.get_race_results(season=ctx.season, round_=ctx.round_)]
)
if ctx.selected_team != "All Teams":
    results_view = results[results["constructor_name"] == ctx.selected_team]
else:
    results_view = results

st.subheader("Classified Race Results")
st.dataframe(
    results_view[
        [
            "position",
            "driver_code",
            "driver_name",
            "constructor_name",
            "grid",
            "positions_gained",
            "laps",
            "points",
            "status",
        ]
    ],
    hide_index=True,
    use_container_width=True,
)

if not ctx.has_lap_data:
    st.info(
        "FastF1 lap timing is unavailable for this race. "
        "Select a race marked `[Laps]` for lap, stint, and pit-stop charts."
    )
    st.stop()

laps = ctx.service.get_laps_frame(season=ctx.season, round_=ctx.round_)
all_drivers = sorted(laps["driver"].dropna().unique().tolist())
picked = ctx.selected_drivers or all_drivers[:4]
picked = [d for d in picked if d in all_drivers] or all_drivers[:4]

clean_only = st.toggle("Clean laps only (green flag, no pit laps, no slow outliers)", value=True)
view_laps = laps[laps["driver"].isin(picked)]
if clean_only:
    view_laps = view_laps[view_laps["is_clean"].astype(bool)]

c1, c2 = st.columns(2)
with c1:
    st.plotly_chart(
        lap_progression_chart(view_laps, title="Lap Time Progression"),
        use_container_width=True,
    )
with c2:
    pos_df = laps[laps["driver"].isin(picked) & laps["position"].notna()].sort_values("lap_number")
    if not pos_df.empty:
        fig_pos = px.line(
            pos_df,
            x="lap_number",
            y="position",
            color="driver",
            markers=False,
            title="Track Position Evolution",
            labels={"lap_number": "Lap", "position": "Position"},
        )
        fig_pos.update_yaxes(autorange="reversed", dtick=2)
        st.plotly_chart(style_figure(fig_pos, height=430), use_container_width=True)

st.subheader("Race Pace Leaderboard (Clean Laps)")
pace = pd.DataFrame(
    [r.model_dump() for r in ctx.service.get_race_pace(season=ctx.season, round_=ctx.round_)]
)
if not pace.empty:
    pace["median_lap_fmt"] = pace["median_lap_s"].apply(format_lap_time)
    st.dataframe(
        pace[
            [
                "driver",
                "team",
                "finish_position",
                "clean_laps",
                "median_lap_fmt",
                "gap_to_best_s",
                "iqr_lap_s",
            ]
        ].round(3),
        hide_index=True,
        use_container_width=True,
    )

stints = pd.DataFrame(
    [r.model_dump() for r in ctx.service.get_stints(season=ctx.season, round_=ctx.round_)]
)
if not stints.empty:
    order = results.sort_values("position")["driver_code"].dropna().tolist()
    st.plotly_chart(
        stint_timeline_chart(stints, driver_order=order),
        use_container_width=True,
    )

col_pit, col_sc = st.columns(2)
with col_pit:
    st.subheader("Pit Stop Performance")
    pit_summary = analyze_pit_stops(laps)
    p1, p2, p3 = st.columns(3)
    p1.metric("Total Stops", pit_summary.total_pit_stops)
    p2.metric(
        "Median Green Loss",
        f"{pit_summary.median_green_loss_s:.2f}s"
        if pit_summary.median_green_loss_s is not None
        else "—",
    )
    p3.metric(
        "SC/VSC Stops",
        pit_summary.sc_vsc_pit_stops,
    )
    if not pit_summary.pit_stops_df.empty:
        st.dataframe(pit_summary.pit_stops_df.round(2), hide_index=True, use_container_width=True)
    st.caption(pit_summary.methodology_note)

with col_sc:
    st.subheader("Safety Car / VSC / Red Flag Laps")
    sc_df = extract_safety_car_laps(laps)
    if not sc_df.empty:
        st.dataframe(sc_df, hide_index=True, use_container_width=True)
    else:
        st.info("No non-green track status laps recorded in this race.")

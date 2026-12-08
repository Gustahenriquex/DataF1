"""Page 01 — Season Overview."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from app.components.charts import championship_progression_chart, style_figure
from app.components.filters import render_global_sidebar
from app.components.theme import apply_cockpit_theme, render_page_header

apply_cockpit_theme()
ctx = render_global_sidebar(require_laps=False)

render_page_header(
    f"Season Overview · {ctx.season}",
    "Championship standings, cumulative points progression, constructor battles, and race winners.",
    badges=[("OBSERVED RESULTS", "ok"), (f"SEASON {ctx.season}", "ok")],
)

summary = ctx.service.get_season_overview_summary(ctx.season)
d_standings = pd.DataFrame([r.model_dump() for r in summary["driver_standings"]])
c_standings = pd.DataFrame([r.model_dump() for r in summary["constructor_standings"]])
progression = pd.DataFrame([r.model_dump() for r in summary["progression"]])
winners_df = pd.DataFrame(summary["winners"])

k1, k2, k3, k4 = st.columns(4)
k1.metric("Total Races", summary["total_races"])
if not d_standings.empty:
    leader = d_standings.iloc[0]
    k2.metric(
        "Drivers' Leader",
        str(leader["driver_name"]),
        f"{leader['points']:.0f} pts · {int(leader['wins'])} wins",
    )
else:
    k2.metric("Drivers' Leader", "Unavailable")
if not c_standings.empty:
    top_team = c_standings.iloc[0]
    k3.metric(
        "Constructors' Leader",
        str(top_team["constructor_name"]),
        f"{top_team['points']:.0f} pts · {int(top_team['wins'])} wins",
    )
else:
    k3.metric("Constructors' Leader", "Unavailable")
coverage = pd.DataFrame([r.model_dump() for r in ctx.service.get_data_coverage(season=ctx.season)])
k4.metric("Races with Telemetry/Laps", len(coverage))

c_left, c_right = st.columns(2)
with c_left:
    if not d_standings.empty:
        fig_d = px.bar(
            d_standings.head(10).iloc[::-1],
            x="points",
            y="driver_name",
            orientation="h",
            color="constructor_name",
            title=f"Drivers' Championship Top 10 (after R{int(d_standings['after_round'].iat[0])})",
            labels={"points": "Points", "driver_name": ""},
        )
        st.plotly_chart(style_figure(fig_d, height=400), use_container_width=True)
    else:
        st.info("Driver standings unavailable for this season.")

with c_right:
    if not c_standings.empty:
        fig_c = px.bar(
            c_standings.iloc[::-1],
            x="points",
            y="constructor_name",
            orientation="h",
            color="wins",
            title="Constructors' Championship Comparison",
            labels={"points": "Points", "constructor_name": "", "wins": "Wins"},
        )
        st.plotly_chart(style_figure(fig_c, height=400), use_container_width=True)
    else:
        st.info("Constructor standings unavailable for this season.")

if not progression.empty:
    tab_drv, tab_con = st.tabs(["Driver Points Progression", "Constructor Points Progression"])
    with tab_drv:
        drv_prog = progression[progression["entity_type"] == "driver"]
        top_ids = (
            drv_prog.groupby("entity_id")["cumulative_points"].max().nlargest(8).index.tolist()
        )
        st.plotly_chart(
            championship_progression_chart(
                drv_prog[drv_prog["entity_id"].isin(top_ids)],
                title="Top 8 Drivers · Cumulative Points Progression",
            ),
            use_container_width=True,
        )
    with tab_con:
        con_prog = progression[progression["entity_type"] == "constructor"]
        st.plotly_chart(
            championship_progression_chart(
                con_prog,
                title="Constructors · Cumulative Points Progression",
            ),
            use_container_width=True,
        )

col_win, col_pod = st.columns(2)
with col_win:
    st.subheader("Race Winners & Grid Positions")
    if not winners_df.empty:
        st.dataframe(
            winners_df[["round", "race_name", "driver_name", "constructor_name", "grid", "points"]],
            hide_index=True,
            use_container_width=True,
        )
with col_pod:
    st.subheader("Podiums & Wins Leaderboard")
    podium_items = [
        {"Driver": drv, "Podiums": cnt, "Wins": summary["wins_by_driver"].get(drv, 0)}
        for drv, cnt in summary["podiums_by_driver"].items()
    ]
    if podium_items:
        st.dataframe(pd.DataFrame(podium_items), hide_index=True, use_container_width=True)

with st.expander("Data Coverage & Completeness"):
    if not coverage.empty:
        st.dataframe(coverage, hide_index=True, use_container_width=True)
    else:
        st.info("No FastF1 lap timing coverage built for this season yet.")

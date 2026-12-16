"""F1 Intelligence legacy dashboard entry point. Run with `uv run f1i app`.

Refactored in Phase 1 to delegate all data access and metrics to `WarehouseService`
(no SQL queries inside the Streamlit presentation layer).
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from f1_intelligence.config import get_settings
from f1_intelligence.exceptions import DatabaseUnavailableError
from f1_intelligence.services import WarehouseService

COMPOUND_COLORS = {
    "SOFT": "#da291c",
    "MEDIUM": "#ffd12e",
    "HARD": "#f0f0ec",
    "INTERMEDIATE": "#43b02a",
    "WET": "#0067ad",
    "UNKNOWN": "#7f7f7f",
}
PLOT_TEMPLATE = "plotly_dark"

st.set_page_config(page_title="F1 Intelligence", page_icon="🏁", layout="wide")


@st.cache_resource
def _service() -> WarehouseService:
    return WarehouseService.from_settings(get_settings())


def fmt_lap(seconds: float) -> str:
    """Format lap time in seconds as `M:SS.mmm`."""
    minutes, sec = divmod(seconds, 60)
    return f"{int(minutes)}:{sec:06.3f}"


# ------------------------------------------------------------------ sidebar ---
st.sidebar.title("🏁 F1 Intelligence")
try:
    service = _service()
    races_list = service.list_races()
except DatabaseUnavailableError as exc:
    st.error(f"No data available. Run `f1i ingest` and `f1i build` first.\n\n{exc.message}")
    st.stop()
except Exception as exc:
    st.error(f"Unable to initialize dashboard.\n\n{exc}")
    st.stop()

if not races_list:
    st.warning("Warehouse is empty. Run `f1i ingest` and `f1i build` first.")
    st.stop()

races = pd.DataFrame([r.model_dump() for r in races_list])
season = int(st.sidebar.selectbox("Season", sorted(races["season"].unique(), reverse=True)))
race_options = races[(races["season"] == season) & (races["has_lap_data"])].sort_values("round")
if race_options.empty:
    st.sidebar.warning("No lap data ingested for this season yet.")
race_label = st.sidebar.selectbox(
    "Race (lap data)",
    list(race_options.itertuples(index=False)),
    format_func=lambda r: f"R{r.round:02d} · {r.race_name}",
)
st.sidebar.caption(
    "Unofficial, non-commercial project. Data: Jolpica-F1 (CC BY-NC-SA 4.0) and FastF1."
)

tab_season, tab_race, tab_compare, tab_quality = st.tabs(
    ["Season overview", "Race analysis", "Driver comparison", "Data coverage"]
)

# ------------------------------------------------------------ season overview ---
with tab_season:
    standings_rows = service.get_driver_standings(season)
    if standings_rows:
        standings = pd.DataFrame([r.model_dump() for r in standings_rows])
        st.subheader(f"Drivers' standings {season} · after round {standings['after_round'].iat[0]}")
        fig = px.bar(
            standings.head(10).iloc[::-1],
            x="points",
            y="driver_name",
            orientation="h",
            color="constructor_name",
            template=PLOT_TEMPLATE,
            labels={"driver_name": ""},
        )
        st.plotly_chart(fig, width="stretch")

    overview = service.get_season_overview_summary(season)
    winners_df = pd.DataFrame(overview["winners"])
    if not winners_df.empty:
        winners = winners_df[
            ["round", "race_name", "driver_name", "constructor_name", "grid"]
        ].rename(columns={"driver_name": "winner"})
        st.subheader("Race winners")
        st.dataframe(winners, hide_index=True, width="stretch")

if race_label is None:
    st.stop()

rnd = int(race_label.round)
laps = service.get_laps_frame(season=season, round_=rnd)
drivers = sorted(laps["driver"].dropna().unique())

# -------------------------------------------------------------- race analysis ---
with tab_race:
    st.subheader(f"{race_label.race_name} {season}")
    picked = st.multiselect("Drivers", drivers, default=drivers[:4])
    clean_only = st.toggle("Clean laps only (green flag, no pit laps, no outliers)", value=True)
    view = laps[laps["driver"].isin(picked)]
    if clean_only:
        view = view[view["is_clean"]]
    fig = px.line(
        view.sort_values("lap_number"),
        x="lap_number",
        y="lap_time_s",
        color="driver",
        markers=True,
        template=PLOT_TEMPLATE,
        labels={"lap_number": "Lap", "lap_time_s": "Lap time (s)"},
        hover_data=["compound", "tyre_life"],
    )
    st.plotly_chart(fig, width="stretch")

    st.subheader("Tyre strategy")
    stints = pd.DataFrame([r.model_dump() for r in service.get_stints(season=season, round_=rnd)])
    results = pd.DataFrame(
        [r.model_dump() for r in service.get_race_results(season=season, round_=rnd)]
    )
    order = results.sort_values("position")["driver_code"].dropna().tolist()
    if not stints.empty:
        stints["laps_span"] = stints["end_lap"] - stints["start_lap"] + 1
        fig = px.bar(
            stints,
            x="laps_span",
            y="driver",
            base="start_lap",
            orientation="h",
            color="compound",
            color_discrete_map=COMPOUND_COLORS,
            template=PLOT_TEMPLATE,
            category_orders={"driver": order},
            labels={"laps_span": "Lap", "driver": ""},
            hover_data=["stint", "start_lap", "end_lap", "tyre_life_start"],
        )
        fig.update_layout(height=max(400, 22 * stints["driver"].nunique()))
        st.plotly_chart(fig, width="stretch")
        st.caption("Ordered by finishing position. Bars start at the stint's first lap.")

# ---------------------------------------------------------- driver comparison ---
with tab_compare:
    pace = pd.DataFrame([r.model_dump() for r in service.get_race_pace(season=season, round_=rnd)])
    if not pace.empty:
        c1, c2 = st.columns(2)
        d1 = c1.selectbox("Driver A", pace["driver"], index=0)
        d2 = c2.selectbox("Driver B", pace["driver"], index=min(1, len(pace) - 1))
        a, b = (pace.set_index("driver").loc[d] for d in (d1, d2))
        m1, m2, m3 = st.columns(3)
        m1.metric(
            f"{d1} median clean lap", fmt_lap(float(a.median_lap_s)), f"n={int(a.clean_laps)}"
        )
        m2.metric(
            f"{d2} median clean lap", fmt_lap(float(b.median_lap_s)), f"n={int(b.clean_laps)}"
        )
        m3.metric("Median gap (B - A)", f"{float(b.median_lap_s - a.median_lap_s):+.3f} s")

        duel = laps[laps["driver"].isin([d1, d2]) & laps["is_clean"]]
        fig = px.box(
            duel,
            x="driver",
            y="lap_time_s",
            color="compound",
            points="all",
            color_discrete_map=COMPOUND_COLORS,
            template=PLOT_TEMPLATE,
            labels={"lap_time_s": "Clean lap time (s)", "driver": ""},
        )
        st.plotly_chart(fig, width="stretch")
        st.caption(
            "Pace = median of clean laps; consistency = IQR. Not fuel- or tyre-corrected yet."
        )
        st.dataframe(
            pace[
                [
                    "driver",
                    "team",
                    "finish_position",
                    "clean_laps",
                    "median_lap_s",
                    "gap_to_best_s",
                    "iqr_lap_s",
                ]
            ].round(3),
            hide_index=True,
            width="stretch",
        )

# -------------------------------------------------------------- data coverage ---
with tab_quality:
    st.subheader("What the data contains")
    coverage = pd.DataFrame([r.model_dump() for r in service.get_data_coverage()])
    st.dataframe(coverage, hide_index=True, width="stretch")
    st.caption("FastF1 lap timing exists from 2018 onwards; earlier seasons have results only.")

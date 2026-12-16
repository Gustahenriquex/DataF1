"""Page 04 — Telemetry."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from app.components.charts import style_figure
from app.components.filters import render_global_sidebar
from app.components.theme import apply_cockpit_theme, format_lap_time, render_page_header
from plotly.subplots import make_subplots

from f1_intelligence.analytics import compare_driver_telemetry
from f1_intelligence.ingestion import load_telemetry_sample

apply_cockpit_theme()
ctx = render_global_sidebar(require_laps=True)

if ctx.round_ is None or not ctx.has_lap_data:
    st.warning("Select a Grand Prix with FastF1 lap timing to inspect telemetry.")
    st.stop()

render_page_header(
    f"Telemetry Cockpit · R{ctx.round_:02d} {ctx.race_name} ({ctx.season})",
    "On-demand FastF1 Speed, Throttle, Brake, Gear, RPM, Lap Delta, and Track Map comparison.",
    badges=[("ON-DEMAND FASTF1", "ok"), ("CHANNEL AUDIT", "ok")],
)

laps = ctx.service.get_laps_frame(season=ctx.season, round_=ctx.round_)
drivers = sorted(laps["driver"].dropna().unique().tolist())

c1, c2, c3, c4 = st.columns(4)
driver_a = c1.selectbox("Driver A", drivers, index=0)
driver_b = c2.selectbox("Driver B", drivers, index=min(1, len(drivers) - 1))
session_type = c3.selectbox("Session", ["R", "Q"], index=0)
lap_mode = c4.selectbox("Lap Selection", ["Fastest Lap", "Specific Lap"], index=0)
specific_lap: int | None = None
if lap_mode == "Specific Lap":
    max_lap = int(laps["lap_number"].max())
    specific_lap = int(st.number_input("Lap Number", min_value=1, max_value=max_lap, value=2))

if not st.button("Load Telemetry Comparison", type="primary"):
    st.info(
        "Click **Load Telemetry Comparison** to fetch high-frequency car telemetry on demand "
        "(keeps local cache disk usage controlled)."
    )
    st.stop()

with st.spinner(f"Loading FastF1 telemetry for {driver_a} vs {driver_b}..."):
    try:
        sample_a = load_telemetry_sample(
            ctx.season,
            ctx.round_,
            driver_a,
            ctx.settings,
            session_type=session_type,
            lap_number=specific_lap,
        )
        sample_b = load_telemetry_sample(
            ctx.season,
            ctx.round_,
            driver_b,
            ctx.settings,
            session_type=session_type,
            lap_number=specific_lap,
        )
    except Exception as exc:
        st.error(f"FastF1 telemetry unavailable for this session: {exc}")
        st.stop()

if not sample_a.get("available") or not sample_b.get("available"):
    st.warning(
        f"Telemetry unavailable — {driver_a}: {sample_a.get('reason', 'OK')} | "
        f"{driver_b}: {sample_b.get('reason', 'OK')}"
    )
    st.stop()

comp = compare_driver_telemetry(sample_a, sample_b)
m1, m2, m3 = st.columns(3)
m1.metric(f"{driver_a} Lap {comp.lap_a}", format_lap_time(sample_a.get("lap_time_s")))
m2.metric(f"{driver_b} Lap {comp.lap_b}", format_lap_time(sample_b.get("lap_time_s")))
missing_all = sorted(set(comp.unavailable_channels_a) | set(comp.unavailable_channels_b))
m3.metric("Unavailable Channels", ", ".join(missing_all) if missing_all else "None")

if missing_all:
    st.warning(f"Explicitly unavailable telemetry channels: {', '.join(missing_all)}")

channels = [
    ch
    for ch in ("Speed", "Throttle", "Brake", "nGear", "RPM")
    if ch in comp.available_channels_a and ch in comp.available_channels_b
]
if channels and "Distance" in comp.frame_a.columns and "Distance" in comp.frame_b.columns:
    fig = make_subplots(
        rows=len(channels) + (1 if not comp.delta_frame.empty else 0),
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        subplot_titles=[
            *channels,
            *(["Lap Delta (B - A, s)"] if not comp.delta_frame.empty else []),
        ],
    )
    for idx, ch in enumerate(channels, start=1):
        fig.add_trace(
            go.Scatter(
                x=comp.frame_a["Distance"],
                y=comp.frame_a[ch],
                name=f"{driver_a} {ch}",
                line=dict(color="#E10600"),
                showlegend=(idx == 1),
            ),
            row=idx,
            col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=comp.frame_b["Distance"],
                y=comp.frame_b[ch],
                name=f"{driver_b} {ch}",
                line=dict(color="#38BDF8"),
                showlegend=(idx == 1),
            ),
            row=idx,
            col=1,
        )
    if not comp.delta_frame.empty:
        fig.add_trace(
            go.Scatter(
                x=comp.delta_frame["Distance"],
                y=comp.delta_frame["delta_b_minus_a_s"],
                name="Delta (s)",
                line=dict(color="#FACC15"),
            ),
            row=len(channels) + 1,
            col=1,
        )
    st.plotly_chart(style_figure(fig, height=220 * (len(channels) + 1)), use_container_width=True)

if {"X", "Y"}.issubset(comp.frame_a.columns):
    st.subheader("Circuit Track Map (Speed Trace)")
    track_df = pd.DataFrame(comp.frame_a)
    color_col = "Speed" if "Speed" in track_df.columns else None
    fig_map = px.scatter(
        track_df,
        x="X",
        y="Y",
        color=color_col,
        color_continuous_scale="Turbo",
        title=f"{driver_a} Circuit Trace",
    )
    fig_map.update_yaxes(scaleanchor="x", scaleratio=1, visible=False)
    fig_map.update_xaxes(visible=False)
    st.plotly_chart(style_figure(fig_map, height=420), use_container_width=True)

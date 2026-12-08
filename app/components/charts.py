"""Plotly dark motorsport chart builders shared across cockpit pages."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from app.components.theme import COMPOUND_COLORS, PALETTE


def style_figure(fig: go.Figure, *, height: int = 420) -> go.Figure:
    """Apply consistent dark telemetry cockpit styling to any Plotly figure."""
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor=PALETTE["bg"],
        plot_bgcolor=PALETTE["surface"],
        font=dict(color=PALETTE["text_primary"], size=12),
        height=height,
        margin=dict(l=40, r=20, t=45, b=40),
        legend=dict(
            bgcolor="rgba(21, 27, 35, 0.85)",
            bordercolor="rgba(243, 244, 246, 0.12)",
            borderwidth=1,
        ),
    )
    fig.update_xaxes(gridcolor="rgba(243, 244, 246, 0.07)", zeroline=False)
    fig.update_yaxes(gridcolor="rgba(243, 244, 246, 0.07)", zeroline=False)
    return fig


def championship_progression_chart(df: pd.DataFrame, *, title: str) -> go.Figure:
    """Line chart of cumulative championship points over rounds."""
    fig = px.line(
        df,
        x="round",
        y="cumulative_points",
        color="entity_name",
        markers=True,
        title=title,
        labels={"round": "Round", "cumulative_points": "Cumulative Points", "entity_name": ""},
    )
    return style_figure(fig, height=430)


def lap_progression_chart(df: pd.DataFrame, *, title: str) -> go.Figure:
    """Line chart of lap times over race laps."""
    fig = px.line(
        df.sort_values("lap_number"),
        x="lap_number",
        y="lap_time_s",
        color="driver",
        markers=True,
        title=title,
        labels={"lap_number": "Lap", "lap_time_s": "Lap Time (s)", "driver": "Driver"},
        hover_data=[c for c in ["compound", "tyre_life", "position"] if c in df.columns],
    )
    return style_figure(fig, height=430)


def stint_timeline_chart(stints_df: pd.DataFrame, *, driver_order: list[str]) -> go.Figure:
    """Horizontal stint strategy timeline ordered by finishing position."""
    work = stints_df.copy()
    work["laps_span"] = work["end_lap"] - work["start_lap"] + 1
    fig = px.bar(
        work,
        x="laps_span",
        y="driver",
        base="start_lap",
        orientation="h",
        color="compound",
        color_discrete_map=COMPOUND_COLORS,
        category_orders={"driver": driver_order},
        title="Tyre Stint Strategy Timeline",
        labels={"laps_span": "Race Lap", "driver": ""},
        hover_data=["stint", "start_lap", "end_lap", "tyre_life_start", "clean_laps"],
    )
    return style_figure(fig, height=max(420, 24 * max(1, work["driver"].nunique())))

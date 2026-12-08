"""Page 06 — Strategy Simulator (wired in Phase 5)."""

from __future__ import annotations

import streamlit as st

from app.components.filters import render_global_sidebar
from app.components.theme import apply_cockpit_theme, render_page_header

apply_cockpit_theme()
ctx = render_global_sidebar(require_laps=False)

render_page_header(
    "Race Strategy Simulator",
    "Counterfactual Monte Carlo pit-strategy & Safety Car simulation engine.",
    badges=[("COUNTERFACTUAL SIMULATION", "sim")],
)

st.info(
    "The Monte Carlo Race Strategy Simulator module is scheduled for Phase 5 and will be "
    "connected here with configurable compounds, pit laps, SC/VSC scenarios, and backtesting."
)

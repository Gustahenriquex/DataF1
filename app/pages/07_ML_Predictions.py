"""Page 07 — ML Predictions (wired in Phase 4)."""

from __future__ import annotations

import streamlit as st

from app.components.filters import render_global_sidebar
from app.components.theme import apply_cockpit_theme, render_page_header

apply_cockpit_theme()
ctx = render_global_sidebar(require_laps=False)

render_page_header(
    "ML Predictions & Temporal Evaluation",
    "Lap time prediction, tyre degradation modeling, and finishing-position probabilities.",
    badges=[("TEMPORAL VALIDATION", "warn")],
)

st.info(
    "Predictive ML models (Lap Time, Tyre Degradation, Finishing Position) "
    "and chronological evaluation reports will be wired in Phase 4."
)

"""Page 08 — AI Race Engineer (wired in Phase 6)."""

from __future__ import annotations

import streamlit as st
from app.components.filters import render_global_sidebar
from app.components.theme import apply_cockpit_theme, render_page_header

apply_cockpit_theme()
ctx = render_global_sidebar(require_laps=False)

render_page_header(
    "AI Race Engineer 2.0",
    "Tool-grounded race strategy and telemetry assistant backed by analytical services.",
    badges=[("TOOL-GROUNDED", "ok")],
)

st.info(
    "AI Race Engineer 2.0 (8 typed analytical tools + grounded synthesis + 30-question benchmark) "
    "will be connected in Phase 6."
)

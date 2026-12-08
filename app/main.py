"""F1 Intelligence 2.0 — Dark Motorsport Cockpit Entry Point."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.navigation import build_navigation  # noqa: E402

st.set_page_config(
    page_title="F1 Intelligence 2.0",
    page_icon="🏁",
    layout="wide",
    initial_sidebar_state="expanded",
)

page = build_navigation()
page.run()

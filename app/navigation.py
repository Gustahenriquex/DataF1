"""Path bootstrap and page navigation registry for the 8-page F1 cockpit."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def build_navigation() -> st.Page:
    """Register all 8 cockpit pages with Streamlit navigation."""
    pages_dir = Path(__file__).resolve().parent / "pages"
    pages = [
        st.Page(str(pages_dir / "01_Season_Overview.py"), title="Season Overview", icon="🏆"),
        st.Page(str(pages_dir / "02_Race_Analysis.py"), title="Race Analysis", icon="🏎️"),
        st.Page(str(pages_dir / "03_Driver_Comparison.py"), title="Driver Comparison", icon="⚔️"),
        st.Page(str(pages_dir / "04_Telemetry.py"), title="Telemetry", icon="📡"),
        st.Page(str(pages_dir / "05_Tyre_Analysis.py"), title="Tyre Analysis", icon="🛞"),
        st.Page(str(pages_dir / "06_Strategy_Simulator.py"), title="Strategy Simulator", icon="🎯"),
        st.Page(str(pages_dir / "07_ML_Predictions.py"), title="ML Predictions", icon="🤖"),
        st.Page(str(pages_dir / "08_AI_Race_Engineer.py"), title="AI Race Engineer", icon="🎙️"),
    ]
    return st.navigation(pages)

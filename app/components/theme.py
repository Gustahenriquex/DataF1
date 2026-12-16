"""Cockpit palette, CSS loader, and reusable HTML badges/headers."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

PALETTE = {
    "bg": "#0B0F14",
    "surface": "#151B23",
    "surface_secondary": "#1C2530",
    "text_primary": "#F3F4F6",
    "text_secondary": "#9CA3AF",
    "accent": "#E10600",
}

COMPOUND_COLORS = {
    "SOFT": "#E10600",
    "MEDIUM": "#FFD12E",
    "HARD": "#F3F4F6",
    "INTERMEDIATE": "#22C55E",
    "WET": "#3B82F6",
    "UNKNOWN": "#6B7280",
}

CSS_PATH = Path(__file__).resolve().parents[1] / "assets" / "cockpit.css"


def apply_cockpit_theme() -> None:
    """Inject the custom dark motorsport CSS once per script run."""
    if CSS_PATH.exists():
        css = CSS_PATH.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def render_page_header(
    title: str, subtitle: str, *, badges: list[tuple[str, str]] | None = None
) -> None:
    """Render a consistent cockpit section header with optional status badges."""
    badge_html = ""
    if badges:
        items = []
        for label, kind in badges:
            cls = f"f1-badge f1-badge-{kind}" if kind in {"ok", "warn", "sim"} else "f1-badge"
            items.append(f'<span class="{cls}">{label}</span>')
        badge_html = f'<div style="margin-top:0.45rem">{"".join(items)}</div>'
    st.markdown(
        f"""
        <div class="f1-header-bar">
            <div class="f1-header-title">{title}</div>
            <div class="f1-header-subtitle">{subtitle}</div>
            {badge_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def format_lap_time(seconds: float | None) -> str:
    """Format seconds as `M:SS.mmm` or `'—'` when unavailable."""
    if seconds is None:
        return "—"
    minutes, sec = divmod(float(seconds), 60)
    return f"{int(minutes)}:{sec:06.3f}"

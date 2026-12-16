"""Page 08 — AI Race Engineer 2.0 (Tool-Grounded Assistant)."""

from __future__ import annotations

import streamlit as st
from app.components.filters import render_global_sidebar
from app.components.theme import apply_cockpit_theme, render_page_header

from f1_intelligence.ai import AIRaceEngineer

apply_cockpit_theme()
ctx = render_global_sidebar(require_laps=False)

mode_label = (
    "LLM-GROUNDED"
    if ctx.settings.llm_provider != "none" and ctx.settings.llm_api_key.get_secret_value()
    else "OFFLINE DETERMINISTIC"
)
render_page_header(
    "AI Race Engineer 2.0",
    "Tool-grounded race strategy, pace, tyre degradation, and ML assistant.",
    badges=[("TOOL-GROUNDED", "ok"), (mode_label, "ok")],
)

engineer = AIRaceEngineer(ctx.service, ctx.settings)

if "ai_history" not in st.session_state:
    st.session_state["ai_history"] = []

suggested = [
    f"Who won {ctx.season} Round {ctx.round_ or 1} and what were the top results?",
    f"Compare race pace and stints for VER and NOR in {ctx.season} R{ctx.round_ or 1}",
    f"Analyze tyre degradation and pit loss for {ctx.season} R{ctx.round_ or 1}",
    f"Simulate 1-stop vs 2-stop race strategy for {ctx.season} R{ctx.round_ or 1}",
]
st.caption("Quick prompts:")
cols = st.columns(2)
selected_prompt: str | None = None
for idx, prompt_text in enumerate(suggested):
    if cols[idx % 2].button(prompt_text, key=f"ai_quick_{idx}"):
        selected_prompt = prompt_text

user_query = st.chat_input(
    "Ask the AI Race Engineer about results, pace, tyres, ML, or strategy..."
)
active_query = selected_prompt or user_query

if active_query:
    resp = engineer.ask(
        active_query,
        season=ctx.season,
        round_=ctx.round_,
        default_drivers=ctx.selected_drivers,
    )
    st.session_state["ai_history"].append(resp.model_dump())

for item in st.session_state["ai_history"]:
    with st.chat_message("user"):
        st.write(item["question"])
    with st.chat_message("assistant"):
        st.markdown(item["answer"])
        st.caption(
            f"Mode: `{item['mode']}` · Grounding Verified: `{item['grounding_verified']}` · "
            f"Tools: `{item['sources']}`"
        )
        if item["tool_calls"]:
            with st.expander("Tool Provenance & Raw Outputs", expanded=False):
                st.json(item["tool_calls"])

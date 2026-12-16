"""Page 06 — Counterfactual Monte Carlo Race Strategy Simulator."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from app.components.charts import style_figure
from app.components.filters import render_global_sidebar
from app.components.theme import apply_cockpit_theme, format_lap_time, render_page_header

from f1_intelligence.simulation import (
    PitStopLossConfig,
    SafetyCarScenario,
    SimulationConfig,
    StrategyPlan,
    TyreCompoundProfile,
    backtest_historical_race,
    calibrate_race_simulation_inputs,
    compare_strategies,
    run_pit_lap_sensitivity,
)

COMPOUNDS = ["SOFT", "MEDIUM", "HARD"]


def _default_profiles() -> tuple[dict[str, TyreCompoundProfile], PitStopLossConfig, int]:
    profiles = {
        "SOFT": TyreCompoundProfile(compound="SOFT", base_pace_s=89.35, deg_slope_s_per_lap=0.085),
        "MEDIUM": TyreCompoundProfile(
            compound="MEDIUM", base_pace_s=90.00, deg_slope_s_per_lap=0.055
        ),
        "HARD": TyreCompoundProfile(compound="HARD", base_pace_s=90.45, deg_slope_s_per_lap=0.032),
    }
    return profiles, PitStopLossConfig(), 57


apply_cockpit_theme()
ctx = render_global_sidebar(require_laps=False)

render_page_header(
    "Race Strategy Simulator",
    "Counterfactual Monte Carlo pit-strategy, Safety Car, and pit-window sensitivity engine.",
    badges=[
        ("COUNTERFACTUAL SIMULATION", "sim"),
        ("DATA-CALIBRATED" if ctx.has_lap_data else "DEFAULT PROFILES", "ok"),
    ],
)

laps_df = pd.DataFrame()
if ctx.round_ is not None and ctx.has_lap_data:
    laps_df = ctx.service.get_laps_frame(season=ctx.season, round_=ctx.round_)

if not laps_df.empty:
    profiles, pit_cfg, total_laps = calibrate_race_simulation_inputs(laps_df)
    st.caption(
        f"Calibrated from **R{ctx.round_:02d} {ctx.race_name} ({ctx.season})** · "
        f"Total laps: `{total_laps}` · Green pit loss: `{pit_cfg.green_pit_loss_s:.1f}s`"
    )
else:
    profiles, pit_cfg, total_laps = _default_profiles()
    st.caption("Using baseline dry-race profiles (select a GP with `[Laps]` to auto-calibrate).")

with st.expander("Simulation & Safety Car Parameters", expanded=False):
    c1, c2, c3, c4 = st.columns(4)
    n_sims = int(c1.slider("Monte Carlo Draws", min_value=100, max_value=2000, value=400, step=50))
    seed = int(c2.number_input("Random Seed", min_value=0, max_value=99999, value=42))
    sc_mode = c3.selectbox(
        "Safety Car Mode",
        ["probabilistic", "none", "fixed_sc", "fixed_vsc"],
        index=0,
    )
    sc_prob = float(
        c4.slider("SC Probability", min_value=0.0, max_value=1.0, value=0.35, step=0.05)
    )
    p1, p2, p3 = st.columns(3)
    green_loss = float(
        p1.number_input(
            "Green Pit Loss (s)", min_value=10.0, max_value=35.0, value=pit_cfg.green_pit_loss_s
        )
    )
    sc_loss = float(
        p2.number_input(
            "SC Pit Loss (s)", min_value=5.0, max_value=25.0, value=pit_cfg.sc_pit_loss_s
        )
    )
    fixed_lap = (
        int(
            p3.number_input(
                "Fixed SC/VSC Lap",
                min_value=2,
                max_value=max(3, total_laps - 2),
                value=total_laps // 2,
            )
        )
        if sc_mode in ("fixed_sc", "fixed_vsc")
        else None
    )

sim_config = SimulationConfig(
    total_laps=max(10, total_laps),
    n_simulations=n_sims,
    seed=seed,
    sc_scenario=SafetyCarScenario(
        mode=sc_mode,  # type: ignore[arg-type]
        sc_probability=sc_prob,
        fixed_lap=fixed_lap,
    ),
    pit_config=PitStopLossConfig(
        green_pit_loss_s=green_loss,
        sc_pit_loss_s=sc_loss,
        vsc_pit_loss_s=sc_loss + 2.0,
    ),
    compound_profiles=profiles,
)

tab_cmp, tab_sens, tab_bt = st.tabs(
    ["Strategy Comparison", "Pit-Window Sensitivity", "Historical Backtest"]
)

with tab_cmp:
    st.subheader("Candidate Strategies")
    s_col1, s_col2 = st.columns(2)
    with s_col1:
        st.markdown("**Strategy A (1-Stop)**")
        a_c1 = st.selectbox("A Stint 1", COMPOUNDS, index=1, key="sim_a_c1")
        a_c2 = st.selectbox("A Stint 2", COMPOUNDS, index=2, key="sim_a_c2")
        a_pit = int(
            st.slider(
                "A Pit Lap",
                min_value=2,
                max_value=sim_config.total_laps - 1,
                value=max(2, int(sim_config.total_laps * 0.42)),
                key="sim_a_pit",
            )
        )
    with s_col2:
        st.markdown("**Strategy B (2-Stop)**")
        b_c1 = st.selectbox("B Stint 1", COMPOUNDS, index=0, key="sim_b_c1")
        b_c2 = st.selectbox("B Stint 2", COMPOUNDS, index=1, key="sim_b_c2")
        b_c3 = st.selectbox("B Stint 3", COMPOUNDS, index=2, key="sim_b_c3")
        b_pit1 = int(
            st.slider(
                "B Pit Lap 1",
                min_value=2,
                max_value=sim_config.total_laps - 3,
                value=max(2, int(sim_config.total_laps * 0.28)),
                key="sim_b_pit1",
            )
        )
        b_pit2 = int(
            st.slider(
                "B Pit Lap 2",
                min_value=b_pit1 + 1,
                max_value=sim_config.total_laps - 1,
                value=max(b_pit1 + 2, int(sim_config.total_laps * 0.65)),
                key="sim_b_pit2",
            )
        )

    plans = [
        StrategyPlan(
            name=f"1-Stop {a_c1[0]}->{a_c2[0]} (L{a_pit})", compounds=[a_c1, a_c2], pit_laps=[a_pit]
        ),
        StrategyPlan(
            name=f"2-Stop {b_c1[0]}->{b_c2[0]}->{b_c3[0]} (L{b_pit1},L{b_pit2})",
            compounds=[b_c1, b_c2, b_c3],
            pit_laps=[b_pit1, b_pit2],
        ),
    ]
    summary = compare_strategies(plans, sim_config)

    k1, k2, k3 = st.columns(3)
    k1.metric("Recommended Strategy", summary.recommended_strategy)
    k2.metric(
        "Best Win Probability",
        f"{summary.win_probabilities[summary.recommended_strategy] * 100:.1f}%",
    )
    k3.metric("SC/VSC Triggered Rate", f"{summary.strategies[0].sc_triggered_rate * 100:.1f}%")

    rows = [
        {
            "Strategy": r.strategy_name,
            "Mean Time (s)": round(r.mean_total_time_s, 2),
            "Median Time (s)": round(r.median_total_time_s, 2),
            "P05-P95 (s)": f"{r.p05_time_s:.1f} - {r.p95_time_s:.1f}",
            "Delta to Best (s)": round(summary.delta_to_best_s[r.strategy_name], 2),
            "Win Prob (%)": round(summary.win_probabilities[r.strategy_name] * 100, 1),
        }
        for r in summary.strategies
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

    dist_rows = [
        {"Strategy": r.strategy_name, "Simulated Race Time (s)": t}
        for r in summary.strategies
        for t in r.simulated_times_s
    ]
    fig_dist = px.box(
        pd.DataFrame(dist_rows),
        x="Strategy",
        y="Simulated Race Time (s)",
        color="Strategy",
        title="Simulated Total Race Time Distribution (Common Random Numbers)",
    )
    st.plotly_chart(style_figure(fig_dist, height=400), use_container_width=True)

with tab_sens:
    st.subheader("1-Stop Pit-Lap Window Sensitivity")
    sc1, sc2 = st.columns(2)
    sens_c1 = sc1.selectbox("Opening Compound", COMPOUNDS, index=1, key="sens_c1")
    sens_c2 = sc2.selectbox("Closing Compound", COMPOUNDS, index=2, key="sens_c2")
    min_w = max(5, int(sim_config.total_laps * 0.2))
    max_w = min(sim_config.total_laps - 3, int(sim_config.total_laps * 0.75))
    candidates = list(range(min_w, max(min_w + 1, max_w + 1), max(1, (max_w - min_w) // 8)))
    sens_df = run_pit_lap_sensitivity([sens_c1, sens_c2], candidates, sim_config)

    fig_sens = go.Figure()
    fig_sens.add_trace(
        go.Scatter(
            x=sens_df["pit_lap"],
            y=sens_df["p95_time_s"],
            mode="lines",
            line=dict(width=0),
            showlegend=False,
        )
    )
    fig_sens.add_trace(
        go.Scatter(
            x=sens_df["pit_lap"],
            y=sens_df["p05_time_s"],
            mode="lines",
            line=dict(width=0),
            fill="tonexty",
            fillcolor="rgba(225, 6, 0, 0.18)",
            name="P05-P95 Band",
        )
    )
    fig_sens.add_trace(
        go.Scatter(
            x=sens_df["pit_lap"],
            y=sens_df["mean_total_time_s"],
            mode="lines+markers",
            line=dict(color="#E10600", width=2.5),
            name="Mean Race Time (s)",
        )
    )
    fig_sens.update_layout(
        title=f"Pit Window Sensitivity ({sens_c1} -> {sens_c2})",
        xaxis_title="Pit Lap",
        yaxis_title="Total Race Time (s)",
    )
    st.plotly_chart(style_figure(fig_sens, height=400), use_container_width=True)

with tab_bt:
    st.subheader("Historical Race Backtest (Leakage-Free Calibration)")
    if laps_df.empty:
        st.info("Select a Grand Prix with `[Laps]` in the sidebar to run a historical backtest.")
    else:
        drivers = sorted(laps_df["driver"].dropna().unique().tolist())
        bt_driver = st.selectbox("Target Driver to Backtest", drivers, index=0)
        bt = backtest_historical_race(laps_df, driver=bt_driver, n_simulations=n_sims, seed=seed)
        b1, b2, b3, b4 = st.columns(4)
        b1.metric("Observed Race Time", format_lap_time(bt.observed_total_time_s))
        b2.metric("Simulated Median", format_lap_time(bt.simulated_median_time_s))
        b3.metric("Absolute Error", f"{bt.absolute_error_s:.1f} s ({bt.relative_error_pct:.2f}%)")
        b4.metric("Inside 90% Interval", "Yes" if bt.within_90pct_interval else "No")
        strat_str = " -> ".join(bt.actual_compounds)
        st.caption(
            f"Actual Strategy: `{strat_str}` at laps `{bt.actual_pit_laps}` · "
            f"{bt.calibration_source_note}"
        )

"""Unit and reproducibility tests for the Monte Carlo race strategy simulator."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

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
    simulate_strategy,
)


def _base_config(*, seed: int = 42, sc_mode: str = "none") -> SimulationConfig:
    return SimulationConfig(
        total_laps=50,
        n_simulations=150,
        seed=seed,
        sc_scenario=SafetyCarScenario(mode=sc_mode),  # type: ignore[arg-type]
        pit_config=PitStopLossConfig(
            green_pit_loss_s=21.0, sc_pit_loss_s=11.0, vsc_pit_loss_s=13.0
        ),
        compound_profiles={
            "SOFT": TyreCompoundProfile(
                compound="SOFT", base_pace_s=89.0, deg_slope_s_per_lap=0.10, lap_noise_std_s=0.25
            ),
            "MEDIUM": TyreCompoundProfile(
                compound="MEDIUM", base_pace_s=89.7, deg_slope_s_per_lap=0.05, lap_noise_std_s=0.25
            ),
            "HARD": TyreCompoundProfile(
                compound="HARD", base_pace_s=90.3, deg_slope_s_per_lap=0.025, lap_noise_std_s=0.25
            ),
        },
    )


def test_simulation_is_deterministic_for_same_seed() -> None:
    plan = StrategyPlan(name="1-Stop M->H", compounds=["MEDIUM", "HARD"], pit_laps=[22])
    r1 = simulate_strategy(plan, _base_config(seed=123))
    r2 = simulate_strategy(plan, _base_config(seed=123))
    assert r1.mean_total_time_s == r2.mean_total_time_s
    assert r1.simulated_times_s == r2.simulated_times_s


def test_strategy_plan_validates_stints_and_pit_laps() -> None:
    with pytest.raises(ValueError, match="compounds"):
        StrategyPlan(name="Bad", compounds=["MEDIUM", "HARD"], pit_laps=[15, 30])
    with pytest.raises(ValueError, match="strictly increasing"):
        StrategyPlan(name="BadOrder", compounds=["SOFT", "MEDIUM", "HARD"], pit_laps=[30, 15])
    with pytest.raises(ValueError, match="strictly between"):
        simulate_strategy(
            StrategyPlan(name="OutOfBounds", compounds=["MEDIUM", "HARD"], pit_laps=[50]),
            _base_config(),
        )


def test_compare_strategies_computes_win_probabilities_and_sc_benefit() -> None:
    one_stop = StrategyPlan(name="1-Stop M->H", compounds=["MEDIUM", "HARD"], pit_laps=[25])
    two_stop = StrategyPlan(
        name="2-Stop S->M->H", compounds=["SOFT", "MEDIUM", "HARD"], pit_laps=[14, 32]
    )

    summary_green = compare_strategies([one_stop, two_stop], _base_config(sc_mode="none"))
    assert sum(summary_green.win_probabilities.values()) == pytest.approx(1.0)
    assert summary_green.recommended_strategy in summary_green.win_probabilities

    # Fixed SC on lap 14 should reduce pit-stop loss for the 2-stop strategy pitting on lap 14.
    cfg_sc = SimulationConfig(
        **_base_config().model_dump(exclude={"sc_scenario"}),
        sc_scenario=SafetyCarScenario(mode="fixed_sc", fixed_lap=14, duration_laps=3),
    )
    summary_sc = compare_strategies([one_stop, two_stop], cfg_sc)
    two_stop_green = next(
        s for s in summary_green.strategies if s.strategy_name == "2-Stop S->M->H"
    )
    two_stop_sc = next(s for s in summary_sc.strategies if s.strategy_name == "2-Stop S->M->H")
    assert two_stop_sc.mean_pit_loss_s < two_stop_green.mean_pit_loss_s


def test_pit_lap_sensitivity_returns_ordered_dataframe() -> None:
    df = run_pit_lap_sensitivity(["MEDIUM", "HARD"], [15, 22, 30], _base_config())
    assert list(df["pit_lap"]) == [15, 22, 30]
    assert (df["p05_time_s"] <= df["mean_total_time_s"]).all()
    assert (df["mean_total_time_s"] <= df["p95_time_s"]).all()


def test_calibration_and_backtest_from_synthetic_race_laps() -> None:
    rng = np.random.default_rng(9)
    rows = []
    for driver, offset in [("VER", 0.0), ("NOR", 0.3), ("LEC", 0.5)]:
        for lap in range(1, 21):
            stint = 1 if lap <= 10 else 2
            comp = "MEDIUM" if stint == 1 else "HARD"
            tyre_life = lap if stint == 1 else lap - 10
            is_in = lap == 10
            is_out = lap == 11
            lap_time = 90.0 + offset + 0.04 * tyre_life + float(rng.normal(0, 0.15))
            if is_in:
                lap_time += 12.0
            if is_out:
                lap_time += 9.0
            rows.append(
                {
                    "driver": driver,
                    "team": "Team",
                    "lap_number": lap,
                    "lap_time_s": lap_time,
                    "stint": stint,
                    "compound": comp,
                    "tyre_life": tyre_life,
                    "track_status": "1",
                    "is_clean": not (is_in or is_out),
                    "is_in_lap": is_in,
                    "is_out_lap": is_out,
                    "pit_in_time_s": 100.0 if is_in else None,
                    "pit_out_time_s": 120.0 if is_out else None,
                }
            )
    laps_df = pd.DataFrame(rows)
    profiles, pit_cfg, total_laps = calibrate_race_simulation_inputs(laps_df)
    assert total_laps == 20
    assert "MEDIUM" in profiles and "HARD" in profiles
    assert pit_cfg.green_pit_loss_s > 15.0

    bt = backtest_historical_race(laps_df, driver="VER", n_simulations=100, seed=42)
    assert bt.actual_compounds == ["MEDIUM", "HARD"]
    assert bt.actual_pit_laps == [10]
    assert bt.relative_error_pct < 5.0

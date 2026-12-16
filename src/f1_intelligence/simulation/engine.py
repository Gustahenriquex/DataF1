"""Reproducible Monte Carlo race strategy simulation engine."""

from __future__ import annotations

import numpy as np
import pandas as pd

from f1_intelligence.simulation.models import (
    SafetyCarScenario,
    SimulationConfig,
    StrategyComparisonSummary,
    StrategyPlan,
    StrategySimulationResult,
    TyreCompoundProfile,
)


def _validate_plan_for_race(plan: StrategyPlan, total_laps: int) -> None:
    for lap in plan.pit_laps:
        if lap <= 1 or lap >= total_laps:
            raise ValueError(
                f"Pit lap {lap} for '{plan.name}' must be strictly between 1 and {total_laps}."
            )


def _sample_neutralization_windows(
    rng: np.random.Generator,
    total_laps: int,
    scenario: SafetyCarScenario,
) -> tuple[set[int], set[int]]:
    """Return `(sc_laps, vsc_laps)` for a single Monte Carlo race draw."""
    sc_laps: set[int] = set()
    vsc_laps: set[int] = set()
    if scenario.mode == "none" or total_laps < 6:
        return sc_laps, vsc_laps

    if scenario.mode in ("fixed_sc", "fixed_vsc"):
        start = scenario.fixed_lap or max(3, total_laps // 2)
        end = min(total_laps, start + scenario.duration_laps)
        target = sc_laps if scenario.mode == "fixed_sc" else vsc_laps
        target.update(range(start, end))
        return sc_laps, vsc_laps

    # Probabilistic mode: sample at most one SC and/or VSC window per race draw.
    if rng.random() < scenario.sc_probability:
        start = int(rng.integers(3, max(4, total_laps - scenario.duration_laps)))
        sc_laps.update(range(start, min(total_laps, start + scenario.duration_laps)))
    if rng.random() < scenario.vsc_probability:
        start = int(rng.integers(2, max(3, total_laps - 2)))
        for lap in range(start, min(total_laps, start + max(1, scenario.duration_laps - 1))):
            if lap not in sc_laps:
                vsc_laps.add(lap)
    return sc_laps, vsc_laps


def _resolve_profile(
    compound: str, profiles: dict[str, TyreCompoundProfile]
) -> TyreCompoundProfile:
    key = compound.upper()
    if key in profiles:
        return profiles[key]
    if "MEDIUM" in profiles:
        return profiles["MEDIUM"]
    return next(iter(profiles.values()))


def _simulate_single_draw(
    rng: np.random.Generator,
    plan: StrategyPlan,
    config: SimulationConfig,
    sc_laps: set[int],
    vsc_laps: set[int],
    lap_z: np.ndarray,
    pit_z: np.ndarray,
    deg_z: np.ndarray,
) -> tuple[float, float]:
    """Simulate one race realization using pre-drawn standard normal variates."""
    total_laps = config.total_laps
    pit_set = set(plan.pit_laps)
    pit_idx = 0
    stint_idx = 0
    tyre_age = 0
    total_time = 0.0
    total_pit_loss = 0.0

    current_profile = _resolve_profile(plan.compounds[stint_idx], config.compound_profiles)
    current_slope = max(
        0.0,
        current_profile.deg_slope_s_per_lap
        + float(deg_z[stint_idx]) * current_profile.deg_uncertainty_std_s,
    )

    for lap in range(1, total_laps + 1):
        tyre_age += 1
        fuel_effect = config.fuel_correction_s_per_lap * (total_laps - lap)
        pace = (
            current_profile.base_pace_s
            + fuel_effect
            + current_slope * max(0, tyre_age - 1)
            + float(lap_z[lap - 1]) * current_profile.lap_noise_std_s
        )
        if lap in sc_laps:
            pace = max(pace, current_profile.base_pace_s * config.sc_scenario.sc_pace_multiplier)
        elif lap in vsc_laps:
            pace = max(pace, current_profile.base_pace_s * config.sc_scenario.vsc_pace_multiplier)
        total_time += max(1.0, pace)

        if lap in pit_set:
            if lap in sc_laps:
                loss = config.pit_config.sc_pit_loss_s + float(pit_z[pit_idx]) * (
                    config.pit_config.sc_pit_std_s
                )
            elif lap in vsc_laps:
                loss = config.pit_config.vsc_pit_loss_s + float(pit_z[pit_idx]) * (
                    config.pit_config.sc_pit_std_s
                )
            else:
                loss = config.pit_config.green_pit_loss_s + float(pit_z[pit_idx]) * (
                    config.pit_config.green_pit_std_s
                )
            loss = max(2.0, loss)
            total_time += loss
            total_pit_loss += loss

            pit_idx += 1
            stint_idx += 1
            tyre_age = 0
            current_profile = _resolve_profile(plan.compounds[stint_idx], config.compound_profiles)
            current_slope = max(
                0.0,
                current_profile.deg_slope_s_per_lap
                + float(deg_z[stint_idx]) * current_profile.deg_uncertainty_std_s,
            )

    return total_time, total_pit_loss


def simulate_strategy(plan: StrategyPlan, config: SimulationConfig) -> StrategySimulationResult:
    """Run Monte Carlo simulation for a single pit-strategy plan."""
    return compare_strategies([plan], config).strategies[0]


def compare_strategies(
    plans: list[StrategyPlan],
    config: SimulationConfig,
) -> StrategyComparisonSummary:
    """Compare candidate strategies using Common Random Numbers across draws."""
    if not plans:
        raise ValueError("At least one `StrategyPlan` is required.")
    for plan in plans:
        _validate_plan_for_race(plan, config.total_laps)

    rng = np.random.default_rng(config.seed)
    n_sims = config.n_simulations
    max_stints = max(len(p.compounds) for p in plans)

    times_by_plan: dict[str, list[float]] = {p.name: [] for p in plans}
    pit_losses_by_plan: dict[str, list[float]] = {p.name: [] for p in plans}
    sc_triggered_count = 0

    for _ in range(n_sims):
        sc_laps, vsc_laps = _sample_neutralization_windows(
            rng, config.total_laps, config.sc_scenario
        )
        if sc_laps or vsc_laps:
            sc_triggered_count += 1
        lap_z = rng.standard_normal(config.total_laps)
        pit_z = rng.standard_normal(max(1, max_stints))
        deg_z = rng.standard_normal(max_stints)

        for plan in plans:
            total_t, pit_l = _simulate_single_draw(
                rng, plan, config, sc_laps, vsc_laps, lap_z, pit_z, deg_z
            )
            times_by_plan[plan.name].append(total_t)
            pit_losses_by_plan[plan.name].append(pit_l)

    results: list[StrategySimulationResult] = []
    sc_rate = sc_triggered_count / n_sims
    for plan in plans:
        arr = np.asarray(times_by_plan[plan.name], dtype=float)
        results.append(
            StrategySimulationResult(
                strategy_name=plan.name,
                compounds=plan.compounds,
                pit_laps=plan.pit_laps,
                n_simulations=n_sims,
                mean_total_time_s=float(np.mean(arr)),
                median_total_time_s=float(np.median(arr)),
                std_total_time_s=float(np.std(arr, ddof=1)) if n_sims > 1 else 0.0,
                p05_time_s=float(np.percentile(arr, 5)),
                p95_time_s=float(np.percentile(arr, 95)),
                mean_pit_loss_s=float(np.mean(pit_losses_by_plan[plan.name])),
                sc_triggered_rate=sc_rate,
                simulated_times_s=[float(v) for v in arr],
            )
        )

    matrix = np.column_stack([times_by_plan[p.name] for p in plans])
    winners = np.argmin(matrix, axis=1)
    win_probs = {plan.name: float(np.mean(winners == idx)) for idx, plan in enumerate(plans)}

    best_mean = min(r.mean_total_time_s for r in results)
    recommended = min(results, key=lambda r: r.mean_total_time_s).strategy_name
    deltas = {r.strategy_name: float(r.mean_total_time_s - best_mean) for r in results}

    return StrategyComparisonSummary(
        strategies=results,
        recommended_strategy=recommended,
        win_probabilities=win_probs,
        delta_to_best_s=deltas,
        methodology_note=(
            f"Counterfactual Monte Carlo simulation (n={n_sims}, seed={config.seed}) using "
            "Common Random Numbers across strategies, fuel-corrected compound degradation, "
            "and SC/VSC pit-loss regimes."
        ),
    )


def run_pit_lap_sensitivity(
    compounds: list[str],
    pit_lap_candidates: list[int],
    config: SimulationConfig,
) -> pd.DataFrame:
    """Sweep a 1-stop pit lap across candidate laps and return mean/p05/p95 race time."""
    if len(compounds) != 2:
        raise ValueError("Pit-lap sensitivity sweep requires exactly 2 compounds (1-stop).")
    plans = [
        StrategyPlan(name=f"Pit L{lap}", compounds=compounds, pit_laps=[lap])
        for lap in pit_lap_candidates
        if 1 < lap < config.total_laps
    ]
    summary = compare_strategies(plans, config)
    rows = [
        {
            "pit_lap": res.pit_laps[0],
            "strategy_name": res.strategy_name,
            "mean_total_time_s": res.mean_total_time_s,
            "p05_time_s": res.p05_time_s,
            "p95_time_s": res.p95_time_s,
            "win_probability": summary.win_probabilities[res.strategy_name],
            "delta_to_best_s": summary.delta_to_best_s[res.strategy_name],
        }
        for res in summary.strategies
    ]
    return pd.DataFrame(rows).sort_values("pit_lap").reset_index(drop=True)

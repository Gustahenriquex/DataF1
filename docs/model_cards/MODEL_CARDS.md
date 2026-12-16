# Model Cards — F1 Intelligence 2.0

All models below were trained and evaluated using strict chronological race splits (`race_order_key` cutoff) on real historical datasets (`Jolpica-F1` 2020–2026 results and `FastF1` 2021, 2022, 2025 R01–R03 laps) with seed `42` (`version: v1_local`, `2026-12-08`).

---

## Model A — Lap Time Predictor (`lap_time_predictor`)

- **Purpose:** Predict clean green-flag race lap time (`lap_time_s`) using pre-race circuit/driver baselines and race-state features.
- **Features:**
  - Numeric: `tyre_age`, `race_phase`, `fuel_burn_proxy_laps_remaining`, `stint`, `fresh_tyre_num`, `grid`, `circuit_prior_lap_s` (strictly shifted prior circuit median), `driver_prior_pace_offset_s` (strictly shifted prior relative pace).
  - Categorical: `compound`, `circuit_id`, `era`.
- **Chronological Split:** Train = `34` races (`30,584` clean laps); Test = `12` unseen future races (`9,856` clean laps, cutoff `202214`).
- **Observed Test Metrics:**

| Candidate | MAE (s) | RMSE (s) | $R^2$ |
|---|---:|---:|---:|
| `historical_baseline` | 7.976 | 12.556 | -0.012 |
| `linear_regression` **(Best)** | **5.447** | **9.312** | **0.443** |
| `random_forest` | 8.494 | 12.458 | 0.004 |
| `gradient_boosting` | 6.253 | 11.011 | 0.222 |

- **Compound Breakdown (`linear_regression`):** `SOFT` MAE `3.674 s` ($n=1639$), `HARD` MAE `4.943 s` ($n=3245$), `MEDIUM` MAE `5.133 s` ($n=3768$), `INTERMEDIATE` MAE `10.257 s` ($n=1191$).
- **Residuals (90% empirical interval):** `p05 = -3.208 s`, `p50 = -0.036 s`, `p95 = +24.794 s`.
- **Limitations:** Wet/drying transitions (`INTERMEDIATE`/`WET`) and track-evolution/weather variations are not yet included in the feature table, explaining the heavy positive tail (`p95`) and lower tree-extrapolation performance across unseen circuits.

---

## Model B — Tyre Degradation Predictor (`tyre_degradation_predictor`)

- **Purpose:** Estimate fuel-adjusted lap-time degradation delta (`deg_delta_s`) relative to the first clean lap of each stint.
- **Features:** `tyre_age`, `lap_in_stint`, `race_phase`, `fuel_burn_proxy_laps_remaining`, `stint`, `fresh_tyre_num`, `driver_prior_pace_offset_s`, `compound`, `circuit_id`, `era`.
- **Chronological Split:** Train = `34` races (`28,983` rows); Test = `12` future races (`9,274` rows, cutoff `202214`).
- **Observed Test Metrics:**

| Candidate | MAE (s) | RMSE (s) | $R^2$ |
|---|---:|---:|---:|
| `historical_baseline` | 1.406 | 2.061 | -0.022 |
| `linear_regression` **(Best)** | **1.203** | **1.840** | **0.186** |
| `random_forest` | 1.236 | 1.995 | 0.043 |
| `gradient_boosting` | 1.255 | 1.950 | 0.086 |

- **Residuals (90% empirical interval):** `p05 = -3.288 s`, `p50 = +0.279 s`, `p95 = +2.124 s`.
- **Limitations:** Fuel mass is unobserved (`0.055 s/lap` linear proxy used), and driver tyre-management lift-and-coast or dirty-air traffic confounds observed stint progression.

---

## Model C — Finishing Position Probability Model (`finishing_position_predictor`)

- **Purpose:** Estimate calibrated pre-race probabilities over finishing tiers (`P1`, `P2_3`, `P4_10`, `P11_PLUS`).
- **Features:** `effective_grid`, `pit_lane_start`, `driver_prior_avg_finish`, `driver_prior_points_avg`, `driver_prior_dnf_rate`, `constructor_prior_points_avg`, `circuit_id`, `constructor_id`, `era`.
- **Chronological Split:** Train = `111` races (`2,219` driver-race rows); Test = `37` future races (`773` rows, cutoff `202505`).
- **Observed Test Metrics:**

| Candidate | Log Loss ↓ | Brier Score ↓ | Accuracy ↑ |
|---|---:|---:|---:|
| `grid_baseline` | 0.7886 | 0.4576 | **0.6818** |
| `logistic_regression` | 0.7954 | 0.4691 | 0.6313 |
| `random_forest` | 0.7687 | 0.4510 | 0.6507 |
| `gradient_boosting` **(Best Log Loss/Brier)** | **0.7222** | **0.4308** | 0.6805 |

- **Limitations:** Does not incorporate practice/qualifying pace deltas beyond starting grid, grid penalties, or in-race reliability/weather shocks.

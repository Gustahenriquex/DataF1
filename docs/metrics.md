# Metric Definitions & Methodological Caveats

All metrics below are computed in `src/f1_intelligence/analytics/` and `dbt/models/` so the Streamlit cockpit, FastAPI backend, and AI Race Engineer report identical values.

---

## 1. Clean Laps (`is_clean`)
A lap is marked clean if and only if:
- `lap_time_s` is non-null and positive
- `lap_number > 1` (excludes standing start)
- `pit_in_time_s` and `pit_out_time_s` are null (excludes in-laps and out-laps)
- `track_status == "1"` (fully green flag)
- `deleted == False` and `is_accurate == True`
- `lap_time_s <= 1.07 * driver_median_candidate_lap_s`

---

## 2. Race Pace & Consistency
- **Median Clean Lap (`median_lap_s`)**: 50th percentile of clean laps for the driver in the race. Preferred over mean because isolated traffic outliers skew the mean.
- **Average Clean Lap (`avg_lap_s`)**: Arithmetic mean of clean laps.
- **Fastest Lap (`fastest_lap_s`)**: Minimum non-null `lap_time_s` across all race laps.
- **Consistency (`iqr_lap_s`, `std_lap_s`, `consistency_cv_pct`)**: Interquartile range ($P_{75} - P_{25}$), sample standard deviation ($n \ge 2$), and coefficient of variation ($100 \cdot \text{std} / \text{mean}$).
- **Caveat**: Observed race pace reflects the driver's combined strategy, fuel load, and traffic.

---

## 3. Tyre Degradation (Observed vs Estimated)
- **Observed Stint Pace**: Actual recorded clean `lap_time_s` progression across `tyre_life` / `lap_in_stint`.
- **Fuel-Corrected Lap Time**:
  $$\text{lap\_time\_corrected}_L = \text{lap\_time}_L - \beta_{\text{fuel}} \cdot (L_{\text{total}} - L)$$
  Default $\beta_{\text{fuel}} = 0.055\text{ s/lap}$ (documented proxy because real fuel mass is unobserved).
- **Estimated Degradation Slope (`s/lap`)**: OLS linear regression of fuel-corrected lap time (or stint-demeaned delta for compound pooling) against `tyre_age`, reported with 95% confidence interval (`scipy.stats.linregress` $t$-interval) and $R^2$. Requires $n \ge 3$ clean laps with non-zero age span.

---

## 4. Pit Stop Time Loss
- **Relative Pit-Lane Loss**:
  $$\Delta_{\text{pit}} = \max\left(0,\; (\text{lap\_time}_{\text{in}} + \text{lap\_time}_{\text{out}}) - 2 \cdot \text{median\_clean\_lap}\right)$$
- **Safety Car / VSC Classification**: Pit stops on laps whose `track_status` contains `4` (Safety Car), `6` (VSC), or `7` (VSC ending) are reported separately from green-flag stops.

---

## 5. Telemetry Comparison
- Telemetry channels (`Distance`, `Speed`, `Throttle`, `Brake`, `nGear`, `RPM`, `X`, `Y`) are loaded on demand via FastF1.
- Unavailable or all-NaN channels are explicitly surfaced in `unavailable_channels` rather than imputed.
- Lap delta (`delta_b_minus_a_s`) interpolates elapsed session time from lap start over the overlapping `[d_min, d_max]` distance grid.

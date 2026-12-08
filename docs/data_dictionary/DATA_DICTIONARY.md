# Data Dictionary — F1 Intelligence 2.0

This document describes all warehouse layers (`raw`, `staging`, `intermediate`, `marts`) and their provenance, types, and quality rules.

---

## 1. Raw Layer (`raw.*`)

Populated idempotently by `f1i ingest` via `replace_partition()` after Pandera contract validation.

### `raw.ingestion_runs`
Execution audit log for every Jolpica and FastF1 ingestion attempt.
| Column | Type | Description |
|---|---|---|
| `run_id` | `TEXT` (PK) | UUID hex identifier for the run |
| `source` | `TEXT` | Upstream source (`jolpica` or `fastf1`) |
| `season` | `INTEGER` | Target championship year |
| `event` | `TEXT` | `season_summary` or `round_XX` |
| `started_at` | `TIMESTAMPTZ` | UTC start timestamp |
| `finished_at` | `TIMESTAMPTZ` | UTC finish timestamp |
| `status` | `TEXT` | `success` or `failed` |
| `records_processed` | `INTEGER` | Valid rows persisted |
| `records_rejected` | `INTEGER` | Rows filtered out during Pandera validation |
| `error_message` | `TEXT` | Truncated failure reason if `status = 'failed'` |

### `raw.jolpica_results`
Classified race results from Jolpica-F1 (`{season}/results`). Natural partition key: `(season)`.
- Key columns: `season`, `round`, `race_name`, `race_date`, `circuit_id`, `circuit_name`, `country`, `driver_id`, `driver_code`, `driver_name`, `constructor_id`, `constructor_name`, `grid`, `position`, `position_text`, `points`, `laps`, `status`, `data_source`, `ingested_at`.

### `raw.jolpica_driver_standings`
Latest driver standings snapshot per season (`{season}/driverStandings`).
- Key columns: `season`, `after_round`, `position`, `points`, `wins`, `driver_id`, `driver_code`, `driver_name`, `constructor_name`, `data_source`, `ingested_at`.

### `raw.fastf1_laps`
Normalized FastF1 race laps (2018+). Natural partition key: `(season, round)`.
- Key columns: `season`, `round`, `event_name`, `driver`, `driver_number`, `team`, `lap_number`, `lap_time_s`, `sector1_s`, `sector2_s`, `sector3_s`, `stint`, `compound`, `tyre_life`, `fresh_tyre`, `pit_in_time_s`, `pit_out_time_s`, `track_status`, `position`, `deleted`, `is_accurate`, `is_clean`, `data_source`, `ingested_at`.

### `raw.fastf1_stints`
Derived driver stint summaries. Natural partition key: `(season, round)`.
- Key columns: `season`, `round`, `driver`, `team`, `stint`, `compound`, `start_lap`, `end_lap`, `laps`, `tyre_life_start`, `fresh_tyre`, `clean_laps`, `data_source`, `ingested_at`.

---

## 2. Staging Layer (`staging.*`, Views)

| Model | Source | Key Transformations |
|---|---|---|
| `stg_results` | `raw.jolpica_results` | Casts `race_date::date`, computes `positions_gained = grid - position` when `grid > 0`. |
| `stg_driver_standings` | `raw.jolpica_driver_standings` | Standardized projection over raw driver standings. |
| `stg_laps` | `raw.fastf1_laps` | Normalizes NULL, empty, and `'None'` compounds to `'UNKNOWN'`; derives `is_in_lap`, `is_out_lap`. |
| `stg_stints` | `raw.fastf1_stints` | Normalizes NULL, empty, and `'None'` compounds to `'UNKNOWN'`. |

---

## 3. Intermediate Layer (`intermediate.*`, Views)

| Model | Purpose |
|---|---|
| `int_championship_progression` | Cumulative round-by-round driver & constructor points and wins computed via window functions over `stg_results`. |
| `int_pit_stops` | Pairs `is_in_lap` with subsequent `is_out_lap`, computes relative `pit_lane_loss_s = (in_lap + out_lap) - 2 * driver_median_clean_lap`, flags `under_safety_car` (`track_status` containing `4`, `6`, or `7`). |
| `int_race_control_events` | Summarizes non-green track status laps (`has_safety_car`, `has_vsc`, `has_red_flag`, `has_yellow_flag`). |
| `int_stint_progression` | Clean race laps joined with stint boundaries (`lap_in_stint`) and `fuel_fraction_remaining = (race_total_laps - lap_number) / race_total_laps`. |

---

## 4. Marts Layer (`marts.*`, Tables)

| Model | Grain | Key Metrics / Consumers |
|---|---|---|
| `mart_race_results` | `(season, round, driver_id)` | Official classification, grid, points, positions gained. |
| `mart_driver_standings` | `(season, driver_id)` | Latest standings snapshot per season. |
| `mart_constructor_standings` | `(season, constructor_id)` | Season constructor points, wins, and rank. |
| `mart_championship_progression` | `(season, round, entity_type, entity_id)` | Season championship progression charts. |
| `mart_laps` | `(season, round, driver, lap_number)` | Lap times, sectors, compound, clean flag, joined with `driver_name`. |
| `mart_stints` | `(season, round, driver, stint)` | Tyre compound, stint span, clean lap count. |
| `mart_race_pace` | `(season, round, driver)` | Clean-lap `median_lap_s`, `mean_lap_s`, `std_lap_s`, `iqr_lap_s`, `gap_to_best_s`. |
| `mart_pit_stops` | `(season, round, driver, pit_lap)` | Pit stop lap, compound swap, green vs SC/VSC flag, estimated `pit_lane_loss_s`. |
| `mart_race_control_events` | `(season, round, lap_number)` | Non-green track status events per race. |
| `mart_tyre_degradation_base` | `(season, round, driver, lap_number)` | Modeling base for tyre degradation and lap-time ML features. |
| `mart_data_coverage` | `(season, round)` | Driver count, total laps, missing times, `% clean`, unknown compounds, non-green laps. |

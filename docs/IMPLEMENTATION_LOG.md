# F1 Intelligence 2.0 — Implementation Log

This log records every engineering phase, architectural decision, file change, command run, and test verification result.

---

## 2026-12-08 — Phase 0: Complete Technical Audit

### Actions Taken
1. Inspected full repository (`src/f1i/`, `dbt/`, `app/`, `tests/`, `.github/workflows/ci.yml`, `docker-compose.yml`, `pyproject.toml`, `README.md`, `docs/ROADMAP.md`, `logs/`, `data/raw/`).
2. Verified baseline tooling and test status:
   - `uv run ruff check .` → Exit `0` (`All checks passed!`)
   - `uv run ruff format --check .` → Exit `0` (`24 files already formatted`)
   - `uv run pytest` → Exit `0` (`52 passed, 3 deselected` — integration/network markers deselected by default `pyproject.toml` `addopts`)
   - `uv run f1i doctor --offline` → Exit `1` (`python`, `packages`, `data_dir`, `fastf1_cache` OK; `disk` WARN `8.0 GB free`; `postgres` FAIL because local Docker Desktop engine is stopped).
3. Inspected local raw dataset inventory (`data/raw/`):
   - Jolpica JSON present for 2020–2026 (`results` and latest `driverStandings`).
   - FastF1 lap parquet files present for 2021 (22 rounds, 23,756 rows), 2022 (22 rounds, 23,577 rows), 2025 (3 rounds, 3,051 rows).
   - Identified literal `'None'` compound values (334 rows in 2022 FastF1 parquet) explaining the dbt warning in `logs/build_2020_2026.txt`, and stale `*__dbt_backup` relation failure in `logs/build_after_backfill.txt`.
4. Created Phase 0 audit artifacts:
   - `docs/architecture/CURRENT_STATE.md`
   - `docs/architecture/TARGET_ARCHITECTURE.md`
   - `docs/architecture/TECHNICAL_DEBT.md`
   - `ROADMAP.md`
   - `docs/IMPLEMENTATION_LOG.md`

### Decisions
- **Git branching:** Create `develop` branch from `main` and use feature branches per phase without force-pushing or altering `main` history.
- **Incremental migration:** Introduce `src/f1_intelligence/` as the canonical modular package while maintaining compatibility shims in `src/f1i/` and preserving `f1i` CLI entry points until migration completes.
- **Database availability:** Since Docker Desktop is currently stopped on this workstation (`8.0 GB` free disk), ensure all analytical services, ML pipelines, simulator, API, and UI can be thoroughly tested offline (unit/API/ML/simulation/AI tests + SQLite/DuckDB/mocked-PostgreSQL test parity where appropriate) while remaining 100% PostgreSQL-17 + dbt-postgres native for production and integration runs.

---

## 2026-12-08 — Phase 1: Architectural Refactoring (`feature/architecture-refactor`)

### Actions Taken
1. Added `scikit-learn`, `scipy`, `fastapi`, `uvicorn[standard]` via `uv add` (updating `pyproject.toml` and `uv.lock`).
2. Created modular `src/f1_intelligence/` package:
   - `exceptions.py`: `F1IntelligenceError`, `ConfigurationError`, `DatabaseUnavailableError`, `DataNotFoundError`, `DataValidationError`, `IngestionError`, `ModelNotAvailableError`, `SimulationError`, `ToolExecutionError`.
   - `config/`: `Settings` (with API, ML artifact, and optional LLM config) and `configure_logging()`.
   - `schemas/`: Pydantic v2 DTOs (`RaceSummary`, `RaceResultRow`, `DriverStandingRow`, `ConstructorStandingRow`, `ChampionshipPointRow`, `StintRow`, `DriverPaceRow`, `PitStopRow`, `DataCoverageRow`, `IngestionRunRecord`, `AvailabilityInfo`, `ErrorResponse`).
   - `database/`: `DatabaseManager`, `WarehouseRepository`, `replace_partition()`, `record_ingestion_run()`.
   - `data/`: `normalize_compound_series()` (fixing literal `'None'` / empty compound bug), `flag_clean_laps()`, `derive_stints()`.
   - `ingestion/`: migrated `jolpica.py` (added `constructor_standings_frame`), `fastf1_loader.py` (added on-demand `load_telemetry_sample`), `pipeline.py` (added `ingestion_runs` tracking and safe env restoration in `run_dbt()`), `keep_awake.py`.
   - `services/`: framework-agnostic `WarehouseService`.
   - `cli.py`: preserved `f1i` commands and added `f1i api`.
3. Preserved full backward compatibility via shims in `src/f1i/` and refactored `app/streamlit_app.py` to remove raw SQL and call `WarehouseService`.
4. Added `tests/unit/test_warehouse_service.py` (6 unit tests).

### Verification
- `ruff check .` → Passed (`0` errors across `src`, `tests`, `app`).
- `ruff format --check .` → Passed (`49 files already formatted`).
- `pytest` (offline unit suite) → `58 passed, 3 deselected`.

---

## 2026-12-08 — Phase 2: Data Engineering & Warehouse Quality (`feature/data-quality`)

### Actions Taken
1. Added Pandera validation contracts (`src/f1_intelligence/data/contracts.py`) for `results`, `driver_standings`, `laps`, and `stints`, filtering structurally invalid rows (`records_rejected`) and enforcing compound normalization (`'None'`/`''`/NULL → `'UNKNOWN'`).
2. Updated `ingest_season()` (`src/f1_intelligence/ingestion/pipeline.py`) to attach provenance (`data_source`, `ingested_at`), ingest `jolpica_constructor_standings`, and record execution metadata in `raw.ingestion_runs`.
3. Added `cleanup_stale_dbt_backups()` before `dbt build`/`run` and `connect_timeout: 3` in `dbt/profiles.yml` to prevent leftover `*__dbt_backup` collisions.
4. Upgraded dbt layers:
   - `staging`: added `stg_driver_standings.sql`; normalized literal `'None'`/`''` compounds in `stg_laps.sql` and `stg_stints.sql`; upgraded `accepted_values` test to error severity.
   - `intermediate`: created `int_championship_progression.sql`, `int_pit_stops.sql`, `int_race_control_events.sql`, `int_stint_progression.sql` + `schema.yml`.
   - `marts`: fixed `mart_driver_standings.sql` lineage via `stg_driver_standings`; created `mart_constructor_standings.sql`, `mart_championship_progression.sql`, `mart_pit_stops.sql`, `mart_race_control_events.sql`, `mart_tyre_degradation_base.sql` + `schema.yml` (`not_null`, `relationships`, `accepted_values`).
   - `dbt/tests/`: added `assert_results_unique_driver_race.sql`, `assert_laps_valid_ranges.sql`, `assert_stints_lap_bounds.sql`.
5. Published `docs/data_dictionary/DATA_DICTIONARY.md`.
6. Added `tests/data_quality/test_contracts.py` (including validation against local 2022 & 2025 raw parquet files).

### Verification
- `ruff check .` & `ruff format --check .` → Passed.
- `pytest` (offline suite including data quality tests) → `63 passed, 3 deselected`.
- Note: live `dbt build` against PostgreSQL requires Docker PostgreSQL running (offline on this workstation; runs in CI service container).

---

## 2026-12-08 — Phase 3: Analytics Engine & Dark Cockpit (`feature/dashboard`)

### Actions Taken
1. Built pure-Python analytical services in `src/f1_intelligence/analytics/`:
   - `race_pace.py`: `compare_drivers()`, `compute_lap_delta()`, `extract_safety_car_laps()`.
   - `tyre_degradation.py`: `analyze_tyre_degradation()` separating observed lap progression from fuel-corrected slope estimation with 95% confidence intervals and $R^2$.
   - `pit_stops.py`: `analyze_pit_stops()` separating green-flag pit stops from SC/VSC pit stops.
   - `telemetry.py`: `compare_driver_telemetry()` aligning FastF1 traces on Distance and reporting unavailable channels explicitly.
2. Documented all formulas and caveats in `docs/metrics.md`.
3. Built the dark motorsport cockpit (`#0B0F14`, `#151B23`, `#1C2530`, `#F3F4F6`, `#9CA3AF`, `#E10600`):
   - Updated `.streamlit/config.toml` and created `app/assets/cockpit.css`.
   - Built `app/main.py`, `app/navigation.py`, `app/components/` (`theme.py`, `filters.py`, `charts.py`).
   - Built all 8 pages under `app/pages/` (Pages 1–5 live against `WarehouseService` + `analytics`; Pages 6–8 scaffolded for Phases 4–6 wiring).
4. Added synthetic analytics unit tests (`tests/unit/test_analytics.py`) and offline `AppTest` cockpit rendering tests across all 8 pages (`tests/unit/test_cockpit_pages.py`).

### Verification
- `ruff check .` & `ruff format --check .` → Passed.
- `pytest` (offline suite) → `75 passed, 3 deselected`.

---

## 2026-12-08 — Phase 4: Machine Learning & Temporal Evaluation (`feature/ml-predictions`)

### Actions Taken
1. Implemented leakage-safe chronological feature engineering (`src/f1_intelligence/features/engineering.py`) using strictly shifted prior-race baselines (`circuit_prior_lap_s`, `driver_prior_pace_offset_s`, `driver_prior_avg_finish`, `constructor_prior_points_avg`).
2. Implemented chronological race splitter and leakage assertion (`src/f1_intelligence/ml/training/splits.py`), metrics (`src/f1_intelligence/ml/evaluation/metrics.py`), trainers for Models A, B, and C (`src/f1_intelligence/ml/training/trainers.py`), reproducible training runner (`src/f1_intelligence/ml/evaluation/runner.py`), and `MLInferenceService` (`src/f1_intelligence/ml/inference/predictor.py`).
3. Wired `f1i train` CLI command and `app/pages/07_ML_Predictions.py`.
4. Executed `f1i train --version v1_local --seed 42` on the real local dataset (Jolpica 2020–2026 + FastF1 2021, 2022, 2025 R01–R03) and documented exact metrics and limitations in `docs/model_cards/MODEL_CARDS.md`:
   - Model A best: `linear_regression` (`MAE=5.447s`, `RMSE=9.312s`, `R²=0.443`, `n_test=9,856`)
   - Model B best: `linear_regression` (`MAE=1.203s`, `RMSE=1.840s`, `R²=0.186`, `n_test=9,274`)
   - Model C best: `gradient_boosting` (`Log Loss=0.7222`, `Brier=0.4308`, `Accuracy=0.6805`, `n_test=773`)
5. Added `tests/ml/test_ml_pipeline.py` (4 tests verifying strict temporal ordering, zero future leakage, determinism, and missing-artifact handling).

### Verification
- `ruff check .` & `ruff format --check .` → Passed (`86` files).
- `pytest tests/ml/test_ml_pipeline.py` → `4 passed`.
- `f1i train --version v1_local --seed 42` → Exit `0`.

---

## 2026-12-15 — Phase 5: Counterfactual Race Strategy Simulator (`feature/strategy-simulator`)

### Actions Taken
1. Built `src/f1_intelligence/simulation/`:
   - `models.py`: Typed Pydantic configs/results (`TyreCompoundProfile`, `PitStopLossConfig`, `SafetyCarScenario`, `StrategyPlan`, `SimulationConfig`, `StrategyComparisonSummary`, `BacktestResult`).
   - `engine.py`: Deterministic Monte Carlo engine with Common Random Numbers (`simulate_strategy`, `compare_strategies`, `run_pit_lap_sensitivity`), supporting green, probabilistic SC/VSC, and fixed SC/VSC regimes.
   - `calibration.py`: Data-driven calibration (`calibrate_race_simulation_inputs`) reusing `analytics.analyze_tyre_degradation` and `analytics.analyze_pit_stops`, plus leakage-free `backtest_historical_race`.
2. Wired `app/pages/06_Strategy_Simulator.py` with Strategy Comparison, Pit-Window Sensitivity, and Historical Backtest tabs.
3. Added `tests/simulation/test_strategy_simulator.py` covering determinism, input validation, SC pit-loss advantage, sensitivity sweeps, calibration, and backtesting.

---

## 2026-12-15 — Phase 6: AI Race Engineer 2.0 (`feature/ai-race-engineer`)

### Actions Taken
1. Built `src/f1_intelligence/ai/`:
   - `tools.py`: `RaceEngineerToolkit` implementing all 8 typed analytical tools (`get_race_results`, `get_driver_race_pace`, `compare_driver_stints`, `analyze_tyre_degradation`, `calculate_pit_loss`, `get_driver_telemetry`, `predict_lap_time`, `simulate_race_strategy`) and `TOOL_SCHEMAS`.
   - `grounding.py`: `verify_numeric_grounding()` enforcing that every numeric token in an answer traces back to tool outputs or the user prompt.
   - `engineer.py`: `AIRaceEngineer` supporting OpenAI-backed grounded synthesis when configured and deterministic tool-grounded synthesis offline, plus explicit out-of-scope and missing-data handling.
2. Wired `app/pages/08_AI_Race_Engineer.py` with interactive chat, quick prompts, grounding verification badge, and tool provenance inspector.
3. Added `tests/ai/test_ai_race_engineer.py` with 30 benchmark questions across 6 categories plus grounding verification tests.

---

## 2026-12-15 — Phase 7: FastAPI Backend, Docker & CI/CD (`feature/api-docker-ci`)

### Actions Taken
1. Implemented FastAPI backend under `api/`:
   - `main.py`: `create_app()`, CORS, HTTP request timing/logging middleware, domain exception handlers (`404`, `503`), and `/health`.
   - `dependencies.py` & `schemas.py`: Typed request/response schemas and DI providers.
   - `routers/warehouse.py` & `routers/intelligence.py`: REST endpoints for seasons, races, results, pace, stints, pit stops, tyre degradation, standings, ML evaluation/prediction, strategy simulation, and AI Race Engineer.
2. Added `Dockerfile` and expanded `docker-compose.yml` to run PostgreSQL 17, FastAPI (`8000`), and Streamlit (`8501`).
3. Updated `.github/workflows/ci.yml` with Ruff checks, full offline test suite, PostgreSQL integration tests, and `dbt parse`.
4. Added `tests/api/test_api.py` covering warehouse, analytics, ML, simulation, AI, and error-mapping endpoints.

---

## 2026-12-15 — Phase 8: Documentation, ADRs & Final Verification (`feature/docs-portfolio`)

### Actions Taken
1. Added Architecture Decision Records (`docs/adr/ADR-001` through `ADR-003`), API Reference (`docs/api/API_REFERENCE.md`), and updated `README.md` with Mermaid architecture diagram, quickstart, and documentation map.
2. Marked Phase 8 documentation and final verification complete in `ROADMAP.md` (screenshots remain unchecked until captured from a live DB/UI session).

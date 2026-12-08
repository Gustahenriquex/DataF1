# F1 Intelligence 2.0 — Engineering Roadmap

**Status Legend:** `[x]` Completed & Verified · `[~]` In Progress · `[ ]` Planned  
**Priorities:** **P0** (Critical / Core) · **P1** (Important Architecture & Capabilities) · **P2** (Enhancements & Optimizations)

---

## Phase 0 — Complete Technical Audit & Baseline Verification · P0
- [x] Inspect full repository (`src/f1i/`, `dbt/`, `app/`, `tests/`, `.github/`, `docker-compose.yml`, `pyproject.toml`)
- [x] Verify baseline tooling (`ruff check`, `ruff format --check`, `pytest` offline suite: 52 passed, `f1i doctor --offline`)
- [x] Document `docs/architecture/CURRENT_STATE.md`
- [x] Document `docs/architecture/TARGET_ARCHITECTURE.md`
- [x] Document `docs/architecture/TECHNICAL_DEBT.md`
- [x] Initialize `ROADMAP.md` and `docs/IMPLEMENTATION_LOG.md`

## Phase 1 — Architectural Refactoring · P0
- [ ] Introduce `src/f1_intelligence/` modular package (`config`, `database`, `ingestion`, `data`, `analytics`, `services`) while preserving `src/f1i/` compatibility shims and `f1i` CLI
- [ ] Implement centralized database engine/session manager and typed repositories (`RaceRepository`, `LapRepository`, `StandingsRepository`, `CoverageRepository`)
- [ ] Define Pydantic domain schemas & consistent domain exceptions
- [ ] Refactor dashboard queries into framework-agnostic `services/` (zero `streamlit` imports in `src/`)
- [ ] Expand Ruff checks to cover `app/` and `api/`
- [ ] Verify existing CLI, dbt, and regression tests pass

## Phase 2 — Data Engineering & Warehouse Quality · P0
- [ ] Implement `raw.ingestion_runs` execution metadata table (`run_id`, `source`, `season`, `event`, `started_at`, `finished_at`, `status`, `records_processed`, `records_rejected`, `error_message`)
- [ ] Add Pandera validation contracts on raw frames and fix `compound` `'None'`/`''` normalization bug
- [ ] Extend ingestion for constructor standings, pit stops, track status/SC/VSC events, and session weather (preserving historical data & idempotency)
- [ ] Add dbt `intermediate/` layer (`int_championship_progression`, `int_pit_stops`, `int_race_control_events`, `int_stint_progression`)
- [ ] Upgrade dbt `marts/` (`mart_constructor_standings`, `mart_championship_progression`, `mart_pit_stops`, `mart_tyre_degradation_base`) and fix `mart_driver_standings` lineage via `staging`
- [ ] Add dbt `unique`, `not_null`, `relationships`, `accepted_values`, and custom singular business-rule tests
- [ ] Publish `docs/data_dictionary/`

## Phase 3 — Professional Dark Dashboard & Core Analytics · P0
- [ ] Implement core analytics module (`src/f1_intelligence/analytics/`): race pace, consistency, sectors, stint progression, pit loss (green vs SC/VSC), tyre degradation curves
- [ ] Apply dark motorsport cockpit palette (`#0B0F14`, `#151B23`, `#1C2530`, `#F3F4F6`, `#9CA3AF`, `#E10600`) and shared UI components (`app/main.py`, `app/navigation.py`, `app/components/`, `app/assets/`)
- [ ] Build 8 multi-page Streamlit pages:
  - [ ] `01_Season_Overview.py`
  - [ ] `02_Race_Analysis.py`
  - [ ] `03_Driver_Comparison.py`
  - [ ] `04_Telemetry.py` (with explicit unavailable-channel indicators)
  - [ ] `05_Tyre_Analysis.py` (observed performance vs estimated degradation)
  - [ ] `06_Strategy_Simulator.py`
  - [ ] `07_ML_Predictions.py`
  - [ ] `08_AI_Race_Engineer.py`
- [ ] Keep legacy `app/streamlit_app.py` working or redirecting cleanly for backward compatibility

## Phase 4 — Advanced Analytics & Machine Learning · P0
- [ ] Leakage-safe feature engineering (`src/f1_intelligence/features/`) using pre-race / pre-lap-only context
- [ ] Model A — Lap Time Prediction (Historical Baseline, Linear/Ridge, Random Forest, Gradient Boosting; MAE, RMSE, R²)
- [ ] Model B — Tyre Degradation Estimation (controlling for fuel proxy, driver pace, track conditions; MAE, RMSE, R²)
- [ ] Model C — Finishing Position Probability (Logistic Regression, Random Forest, Gradient Boosting; Log Loss, Brier Score, Accuracy)
- [ ] Chronological train/test split, residual analysis, model artifact versioning, and `docs/model_cards/`
- [ ] Automated ML leakage & reproducibility tests (`tests/ml/`)

## Phase 5 — Race Strategy Simulator · P1
- [ ] Tyre pace + degradation + uncertainty model
- [ ] Pit stop loss model (pit lane time, stationary time, green vs SC/VSC relative loss)
- [ ] Monte Carlo simulation engine with configurable random seeds, SC/VSC scenarios, confidence intervals, and sensitivity analysis
- [ ] Historical race backtesting separating calibration events from evaluation events
- [ ] Simulation unit & reproducibility tests (`tests/simulation/`)

## Phase 6 — AI Race Engineer 2.0 · P0 (Core) / P1 (Full Eval)
- [ ] Implement 8 typed, validated analytical tools (`get_race_results`, `get_driver_race_pace`, `compare_driver_stints`, `analyze_tyre_degradation`, `calculate_pit_loss`, `get_driver_telemetry`, `predict_lap_time`, `simulate_race_strategy`)
- [ ] Build grounded AI Race Engineer orchestrator (LLM-backed when key is configured + deterministic tool-grounded synthesizer fallback offline)
- [ ] Create ~30-question evaluation benchmark covering all 6 categories + automated grounding/hallucination checks (`tests/ai/`)

## Phase 7 — FastAPI Backend, Infrastructure & CI/CD · P0/P1
- [ ] Implement FastAPI backend (`api/main.py`, `routers/`, `schemas/`, `dependencies.py`) with all required endpoints, Pydantic validation, OpenAPI docs, request logging, and health checks
- [ ] Add `Dockerfile` and extend `docker-compose.yml` (Postgres + API + Streamlit)
- [ ] Update `.github/workflows/ci.yml` (Ruff, pytest unit/ml/simulation/ai/data_quality/integration, dbt build/test checks)
- [ ] Update `.env.example` with placeholders only (no committed secrets)

## Phase 8 — Documentation, ADRs & Portfolio Packaging · P0
- [ ] Write ADRs (`docs/adr/`), API docs (`docs/api/`), and comprehensive English `README.md`
- [ ] Capture screenshots from running application into `docs/screenshots/` (when DB/UI verified)
- [ ] Final full test, lint, and audit verification

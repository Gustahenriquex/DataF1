# Target Architecture — F1 Intelligence 2.0

## 1. Architectural Principles

1. **Preserve working foundations**: Keep the layered ELT pipeline (`raw` → `staging` → `marts`), `uv` + lockfile, `pydantic-settings`, structured JSON logging, and dbt-postgres warehouse while evolving the codebase incrementally.
2. **Single source of truth (`src/f1_intelligence/services/` & `src/f1_intelligence/analytics/`)**: All analytical calculations, ML inference, and strategy simulations live in framework-agnostic Python domain services. Streamlit UI pages, FastAPI routers, CLI commands, and AI Race Engineer tools call the same underlying services—preventing divergence between dashboard numbers, API responses, and LLM answers.
3. **Zero-Streamlit business logic**: Domain modules (`ingestion`, `analytics`, `features`, `ml`, `simulation`, `ai`, `services`, `database`) must never import `streamlit`.
4. **Backward compatibility during migration**: Maintain the existing `f1i` CLI entry point (`pyproject.toml` `[project.scripts]`) and compatibility shims in `src/f1i/` during incremental migration to `src/f1_intelligence/`, removing shims only after all callers and tests are updated and verified.
5. **Scientific validity & anti-hallucination**:
   - Strict chronological train/test splits and pre-race-only feature computation (no target or future-lap leakage).
   - Explicit distinction between **observed metrics**, **statistical estimates**, **ML predictions**, and **counterfactual simulations**.
   - Tool-grounded AI Race Engineer: every numerical claim must trace back to typed tool outputs.

---

## 2. Target Repository Layout

```text
app/
  main.py                       # Multi-page Streamlit entry point, theme, global filters
  navigation.py                 # Page registry & navigation helpers
  pages/
    01_Season_Overview.py       # Championship standings, progression, constructor/driver trends
    02_Race_Analysis.py         # Results, lap progression, stints, pit stops, SC/VSC events
    03_Driver_Comparison.py     # Multi-driver pace, consistency, sectors, stints, position changes
    04_Telemetry.py             # Speed, throttle, brake, gear, RPM, delta, track map (on-demand)
    05_Tyre_Analysis.py         # Observed stint pace vs estimated degradation & strategy comparison
    06_Strategy_Simulator.py    # Interactive Monte Carlo race strategy builder & backtest view
    07_ML_Predictions.py        # Lap time, tyre degradation, finishing position models & metrics
    08_AI_Race_Engineer.py      # Interactive evidence-grounded AI Race Engineer chat & tool trace
  components/                   # Pure UI widgets, Plotly dark charts, KPI cards, availability badges
  assets/                       # Custom dark motorsport CSS

api/
  main.py                       # FastAPI app, lifespan DB pool, request logging, exception handlers
  dependencies.py               # Settings, DB session/repository, service providers
  schemas/                      # Pydantic request/response DTOs
  routers/                      # health, metadata, races, drivers, telemetry, predictions, strategy, assistant

src/f1_intelligence/
  config/                       # Typed Settings, constants, logging setup
  database/                     # SQLAlchemy engine/session management, repositories, migrations/DDL
  ingestion/                    # Jolpica-F1 & FastF1 clients, rate limiters, retries, run manifests
  data/                         # Pandera raw/processed schemas, clean-lap & stint transforms, coverage
  analytics/                    # Race pace, consistency, sector splits, pit loss, track/SC summaries
  features/                     # Leakage-safe feature engineering for ML & degradation modeling
  ml/
    training/                   # Chronological splits, baselines, Ridge/Linear, RF, GBR trainers
    inference/                  # Versioned artifact loading & prediction services
    evaluation/                 # MAE/RMSE/R², LogLoss/Brier, residual & calibration diagnostics
  simulation/                   # Tyre/pit/SC models, deterministic & Monte Carlo race simulator, backtesting
  ai/
    tools/                      # Typed analytical tools with validation, limits & grounding checks
    agent.py                    # Intent/tool orchestration + deterministic fallback when no LLM key
    benchmark.py                # ~30-question evaluation harness
  services/                     # Facade services shared by Dashboard, API, CLI, and AI tools
  cli.py                        # `f1i` Typer CLI (`doctor`, `ingest`, `build`, `train`, `evaluate`, `api`, `app`)

dbt/
  models/
    staging/                    # Typed, null/clean-handled views over `raw.*`
    intermediate/               # Enriched joins (pit stops, stint laps, race metadata, clean pace bases)
    marts/                      # Analytical tables consumed by services & BI
  tests/                        # Custom singular dbt tests
  macros/                       # Schema naming & reusable SQL macros

tests/
  unit/
  integration/
  data_quality/
  ml/
  simulation/
  ai/

docs/
  architecture/
  data_dictionary/
  model_cards/
  adr/
  api/
  screenshots/

scripts/
.github/workflows/
```

---

## 3. Target Data Flow

```mermaid
flowchart LR
    J["Jolpica-F1 API"] --> ING["Ingestion Service\n(Retry + RateLimit + Manifest)"]
    F["FastF1 API / Cache"] --> ING
    ING --> RAW_FILES["Immutable Raw Files\n(data/raw/*.json, *.parquet)"]
    ING --> PG_RAW["PostgreSQL: raw.*\n+ ingestion_runs"]
    PG_RAW --> DBT_STG["dbt: staging.* (views)"]
    DBT_STG --> DBT_INT["dbt: intermediate.*"]
    DBT_INT --> DBT_MARTS["dbt: marts.* (tables)"]
    DBT_MARTS --> REPO["Repositories & Services\n(src/f1_intelligence/services)"]
    RAW_FILES -.->|"On-demand telemetry"| TELEM["Telemetry Service"]
    TELEM --> REPO
    REPO --> UI["Streamlit Cockpit (app/)"]
    REPO --> API["FastAPI Backend (api/)"]
    REPO --> AI["AI Race Engineer Tools (ai/)"]
    REPO --> ML["ML Training & Inference (ml/)"]
    ML --> SIM["Strategy Simulator (simulation/)"]
    SIM --> REPO
```

---

## 4. Target Data & Warehouse Design

1. **Ingestion Observability (`raw.ingestion_runs`)**:
   - Tracks `run_id`, `source`, `season`, `event`, `started_at`, `finished_at`, `status`, `records_processed`, `records_rejected`, `error_message`.
   - Every ingestion attempt (success, partial, or failure) is recorded transactionally.
2. **Additional Historical Entities**:
   - Constructors standings (`jolpica_constructor_standings`), round-by-round progression (`jolpica_driver_standings` keyed by `season, after_round` or derived from race results), pit stops (`fastf1_pit_stops` / `jolpica_pit_stops`), race control / track status events (SC, VSC, red flags), and weather summaries per session.
3. **dbt Layered Architecture**:
   - `staging`: normalized types, empty-string-to-null/UNKNOWN cleanup (`stg_laps`, `stg_results`, `stg_stints`, `stg_driver_standings`, `stg_pit_stops`, `stg_race_control`).
   - `intermediate`: `int_clean_laps`, `int_stint_progression`, `int_pit_stops`, `int_race_control_events`, `int_championship_progression`.
   - `marts`: `mart_race_results`, `mart_driver_standings`, `mart_constructor_standings`, `mart_championship_progression`, `mart_laps`, `mart_stints`, `mart_race_pace`, `mart_pit_stops`, `mart_tyre_degradation_base`, `mart_data_coverage`.
   - Comprehensive dbt schema tests (`unique`, `not_null`, `relationships`, `accepted_values`) + custom singular business rules.

---

## 5. Target Analytical, ML, Simulation, and AI Layers

- **Analytics**: Pure Python + SQL-backed calculations for race pace (median/mean/IQR/std), sector deltas, stint pace progression, pit-lane time loss (green vs SC/VSC), and circuit baselines.
- **ML Models**:
  - Model A: Lap Time Prediction (Historical Baseline, Ridge/Linear Regression, Random Forest, Gradient Boosting; MAE/RMSE/R²).
  - Model B: Tyre Degradation Estimation (controlling for fuel-burn proxy, traffic/clean flags, driver pace, track conditions; MAE/RMSE/R²).
  - Model C: Finishing Position Probability (Logistic Regression, Random Forest, Gradient Boosting; Log Loss, Brier Score, Accuracy).
  - Strict walk-forward / chronological evaluation, persisted model artifacts + metadata + model cards.
- **Strategy Simulator**:
  - Configurable starting compound, pit stops, pit laps, subsequent compounds, SC/VSC probabilities, pace variance, random seed.
  - Monte Carlo simulation returning mean/median race time, confidence intervals, position distributions, strategy comparison, and sensitivity analysis, plus historical backtesting.
- **AI Race Engineer 2.0**:
  - Typed tool suite (`get_race_results`, `get_driver_race_pace`, `compare_driver_stints`, `analyze_tyre_degradation`, `calculate_pit_loss`, `get_driver_telemetry`, `predict_lap_time`, `simulate_race_strategy`).
  - Works with an LLM provider when configured via environment variables AND supports deterministic structured mode / offline evaluation without fabricating numbers.

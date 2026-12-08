# Current State — F1 Intelligence (Phase 0 Audit)

**Repository:** `https://github.com/Gustahenriquex/DataF1.git` (`main` at commit `ae68a91`)  
**Audit Date:** 2026-12-08  
**Runtime Environment:** Windows (`Python 3.13.2`), managed with `uv`, PostgreSQL 17 via Docker Compose (`docker-compose.yml`).

---

## 1. Executive Summary

The existing repository is a well-structured **Phase 1 MVP** ("vertical slice") of a layered ELT Formula 1 analytics platform. It already implements typed configuration, structured logging, a Typer CLI (`f1i`), rate-limited/retried Jolpica-F1 ingestion, FastF1 race lap ingestion, idempotent partition replacement into PostgreSQL `raw.*`, a dbt-postgres project (`staging` views + `marts` tables), a single-file Streamlit dashboard, and an offline unit test suite (52 tests passing, Ruff clean).

However, **Phases 2–8 of the target platform do not exist yet**: there is currently no domain service layer (`services`), no FastAPI backend (`api/`), no telemetry/tyre-degradation/pit-loss analytics, no ML training/inference pipeline, no race strategy simulator, and no AI Race Engineer. Additionally, several data-quality, dbt reliability, and architectural coupling issues were identified in the existing MVP.

---

## 2. Current Architecture & File Inventory

### 2.1 Python Package (`src/f1i/`)

| Module | Purpose | Observations |
|---|---|---|
| `src/f1i/__init__.py` | Package version resolution via `importlib.metadata` | Clean |
| `src/f1i/config.py` | `Settings(BaseSettings)` (`F1I_` prefix), `PROJECT_ROOT`, `database_url` (`URL.create` masking password), `get_settings()` | Clean, well-tested |
| `src/f1i/log.py` | `JsonFormatter`, `configure_logging()` (console text/json + rotating JSON-lines `logs/f1i.log`), `_OWNED_MARKER` idempotency | Clean, well-tested |
| `src/f1i/cli.py` | Typer CLI (`config`, `doctor`, `ingest`, `build`, `app`) | Clean entry point (`f1i = "f1i.cli:app"`) |
| `src/f1i/doctor.py` | Environment health checks (`python`, `packages`, `data_dir`, `fastf1_cache`, `disk`, `postgres`, `jolpica`) | Clean, defensive error handling |
| `src/f1i/keep_awake.py` | Windows `SetThreadExecutionState` context manager for long backfills | Clean |
| `src/f1i/storage.py` | `get_engine()`, `replace_partition()` (transactional `DELETE` + `df.to_sql(..., if_exists="append")`) | Creates tables via pandas `to_sql` inference; no explicit DDL/constraints or run manifest |
| `src/f1i/pipeline.py` | `parse_rounds()`, `ingest_season()`, `_with_rate_limit_waits()`, `_race_laps()`, `run_dbt()` | Orchestrates ingestion; mutates `os.environ` in `run_dbt()`; no ingestion metadata table |
| `src/f1i/ingest/jolpica.py` | `RateLimiter`, `JolpicaClient` (`httpx` + `tenacity`), `results_frame()`, `driver_standings_frame()` | Clean pagination, rate limiting, disk JSON caching |
| `src/f1i/ingest/fastf1_loader.py` | `load_race_laps()`, `normalise_laps()` (FastF1 `3.9.0`, `telemetry=False`, `weather=False`, `messages=False`) | Only loads race `"R"` laps; does not capture pit stops, race control, weather, or telemetry |
| `src/f1i/transform/laps.py` | `flag_clean_laps()`, `derive_stints()` | Solid domain logic, unit-tested |

### 2.2 dbt Warehouse (`dbt/`)

- **Configuration:** `dbt/dbt_project.yml`, `dbt/profiles.yml` (env-var driven), `dbt/macros/generate_schema_name.sql`.
- **Sources (`dbt/models/staging/sources.yml`):** `raw.jolpica_results`, `raw.jolpica_driver_standings`, `raw.fastf1_laps`, `raw.fastf1_stints`.
- **Staging (`staging.*` views):**
  - `stg_results.sql` (casts `race_date::date`, computes `positions_gained`)
  - `stg_laps.sql` (`coalesce(compound, 'UNKNOWN')`, `is_in_lap`, `is_out_lap`)
  - `stg_stints.sql` (pass-through over `raw.fastf1_stints`)
- **Intermediate layer:** Does **not** exist yet.
- **Marts (`marts.*` tables):**
  - `mart_race_results.sql` (pass-through of `stg_results`)
  - `mart_driver_standings.sql` (reads directly from `source('raw', 'jolpica_driver_standings')`, bypassing staging, filtering to `max(after_round)` per season)
  - `mart_laps.sql` (joins `stg_laps` with `stg_results` on `season`, `round`, `driver_code = driver`)
  - `mart_stints.sql` (pass-through of `stg_stints`)
  - `mart_race_pace.sql` (clean-lap median/mean/std/IQR + `gap_to_best_s`, joined with `stg_results`)
  - `mart_data_coverage.sql` (per-race counts of drivers, laps, missing times, `% clean`, unknown compound, non-green laps)
- **dbt Tests:**
  - `not_null` on 3 columns of `stg_results` and 2 columns of `stg_laps`.
  - `accepted_values` on `stg_laps.compound` (severity: `warn`).
  - `dbt/tests/assert_race_pace_unique.sql` (singular uniqueness check on `mart_race_pace`).

### 2.3 Streamlit Application (`app/streamlit_app.py`)

Single-file 215-line application with 4 tabs (`Season overview`, `Race analysis`, `Driver comparison`, `Data coverage`):
- Queries `marts.*` directly using `pd.read_sql(text(sql), conn)` inside `@st.cache_data(ttl=600)` — **SQL queries and formatting live inside the UI module**.
- Uses Plotly Express with `plotly_dark` template and `.streamlit/config.toml` (`backgroundColor = "#0f1117"`, `primaryColor = "#e10600"`).
- Note: `app/streamlit_app.py` calls `st.plotly_chart(..., width="stretch")` and `st.dataframe(..., width="stretch")` (Streamlit `1.65.0`).

### 2.4 Tests, CI, and Tooling

- **Tests (`tests/`):** 55 tests total across 7 test modules (`test_cli.py`, `test_config.py`, `test_doctor.py`, `test_jolpica.py`, `test_laps.py`, `test_log.py`, `test_app.py`, plus `conftest.py`).
  - Default `uv run pytest`: **52 passed, 3 deselected** (`2` integration tests in `test_doctor.py` and `test_app.py`, `1` network test in `test_doctor.py`).
- **Lint/Format:** `uv run ruff check .` and `uv run ruff format --check .` pass cleanly on all 24 checked Python files.
- **CI (`.github/workflows/ci.yml`):** Runs on `push` to `main` and `pull_request`: PostgreSQL 17 service container, `uv sync --locked`, `ruff check`, `ruff format --check`, `pytest --cov=f1i`, `pytest -m integration`.
- **Containerization:** `docker-compose.yml` runs PostgreSQL 17 (`f1i-postgres`) bound to `127.0.0.1:5432`. No `Dockerfile` for app/API yet.

---

## 3. Observed Local Data & Runtime State

- **Raw files on disk (`data/raw/`):**
  - **Jolpica (`data/raw/jolpica/`):** Results and latest driver standings JSON for **2020–2026** (7 seasons, 2,992 result rows across 2020–2026 per `logs/build_2020_2026.txt`).
  - **FastF1 (`data/raw/fastf1/`):**
    - `2021`: 22 rounds (23,756 lap rows)
    - `2022`: 22 rounds (23,577 lap rows; contains **334 rows** where `compound` is the literal string `'None'`)
    - `2025`: 3 rounds (3,051 lap rows)
    - `2020`, `2023`, `2024`, `2026`: 0 FastF1 lap parquet files currently on disk (earlier `fastf1 3.8.3` ingest failed with `SessionNotAvailableError` / HTTP 401 before commit `ae68a91` upgraded `fastf1` to `3.9.0`).
  - **FastF1 cache (`data/cache/fastf1/`):** ~312.5 MB across 330 cached files.
- **Local PostgreSQL status:** Currently offline (`dockerDesktopLinuxEngine` daemon not running; `f1i doctor --offline` reports `postgres [FAIL]` and `disk [WARN] 8.0 GB free on C:\`).
- **Previous build logs (`logs/`):**
  - `logs/build_2020_2026.txt` shows `PASS=15 WARN=1 ERROR=0` (warning from `accepted_values` on `stg_laps.compound` due to literal `'None'` string in 2022 data).
  - `logs/build_after_backfill.txt` failed with `relation "*__dbt_backup" already exists` in PostgreSQL from an interrupted dbt run.

---

## 4. Missing Capabilities Relative to F1 Intelligence 2.0

| Capability | Current Status |
|---|---|
| `src/f1_intelligence/` modular domain packages (`services`, `analytics`, `database`, `features`, `ml`, `simulation`, `ai`) | Not implemented |
| Ingestion run manifest (`raw.ingestion_runs`), Pandera validation contracts, constructor standings, pit stops, SC/VSC/weather | Not implemented |
| dbt `intermediate/` layer, relationship/uniqueness tests across all models, data dictionary | Not implemented |
| Multi-page dark cockpit (`app/main.py` + 8 pages: Telemetry, Tyre Analysis, Strategy Simulator, ML Predictions, AI Race Engineer) | Not implemented (only 4-tab `app/streamlit_app.py`) |
| Predictive ML models (Lap Time, Tyre Degradation, Finishing Position) + chronological validation + model cards | Not implemented |
| Race Strategy Simulator (Tyre/Pit/SC models + Monte Carlo + backtesting) | Not implemented |
| AI Race Engineer 2.0 (8 typed tools + grounded LLM/deterministic orchestration + 30-question benchmark) | Not implemented |
| FastAPI backend (`api/`) + Dockerfile + full Docker Compose stack | Not implemented |

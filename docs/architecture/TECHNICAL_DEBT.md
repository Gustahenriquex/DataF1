# Technical Debt & Risk Register — F1 Intelligence

**Audit Date:** 2026-12-08  
**Severity Classification:**  
- **P0 — Critical issues** (correctness, data integrity, architectural coupling, security, reproducibility)  
- **P1 — Important architectural improvements** (scalability, testability, modularity, observability)  
- **P2 — Enhancements and optimizations** (ergonomics, performance tuning, polish)

---

## P0 — Critical Issues

| ID | Area | Finding | Impact | Remediation |
|---|---|---|---|---|
| **TD-01** | UI / Architecture | `app/streamlit_app.py` executes raw SQL directly against `marts.*` (`pd.read_sql(text(sql), conn)`), embedding queries, formatting, and presentation in one file. | Future FastAPI endpoints and AI Race Engineer cannot reuse analytical queries without duplicating SQL/logic; violates single source of truth. | Extract typed repositories and framework-agnostic domain services (`src/f1_intelligence/database/`, `services/`, `analytics/`). |
| **TD-02** | Data Quality | FastF1 2022 raw parquet contains 334 rows with `compound == 'None'` (literal string, not SQL `NULL`), causing `stg_laps` `coalesce(compound, 'UNKNOWN')` to pass `'None'` downstream and trigger dbt test warnings. | Corrupts compound grouping, stint summaries, and tyre-degradation analysis; breaks strict `accepted_values` tests. | Normalize `None`, `'None'`, `''`, `'nan'` to `'UNKNOWN'` in Python normalization AND `stg_laps.sql`, enforced by Pandera contracts and dbt error-level tests. |
| **TD-03** | Data Engineering / Idempotency | `storage.replace_partition()` creates `raw.*` tables dynamically via `pandas.DataFrame.to_sql()`, with no primary keys, constraints, indexes, or run-audit table (`raw.ingestion_runs`), and `inspect(conn).has_table()` silently creates schema drift risk across seasons. | Failed ingestions leave no audit trail; missing indexes degrade query speed; column type drift can break dbt views. | Add explicit schema/DDL management (`ingestion_runs`), Pandera validation before DB write, and indexed natural keys. |
| **TD-04** | dbt Reliability | `logs/build_after_backfill.txt` failed because leftover `*__dbt_backup` relations existed in PostgreSQL after an interrupted dbt run; `mart_driver_standings.sql` bypasses `staging` by reading `source('raw', 'jolpica_driver_standings')` directly. | Blocks automated `f1i build` / CI recovery; breaks dbt lineage (`raw` → `staging` → `marts`). | Route `mart_driver_standings` through `stg_driver_standings`; provide safe cleanup macro/command or pre-build check for stale `__dbt_backup` views/tables; add `unique`, `not_null`, `relationships`, and `accepted_values` tests across all layers. |
| **TD-05** | Package / Dependency Bounds | `pyproject.toml` lacks dependencies required for Phases 4–7 (`scikit-learn`, `scipy`, `fastapi`, `uvicorn`, `openai`/`anthropic`/LLM client or structured abstraction, `httpx` already present). `ruff` only lints `src` and `tests` (`app/` and future `api/` are excluded). | Linting gaps in UI/API code; ML/API/AI dependencies untracked in `uv.lock`. | Expand `[tool.ruff].src` to include `app` and `api`; add required packages incrementally with locked `uv.lock`. |
| **TD-06** | Local Runtime / Disk | Local Docker Desktop PostgreSQL is stopped (`f1i doctor` fails on DB connection) and `C:\` has only `8.0 GB` free (`DISK_WARN_BELOW_GB = 10.0`). | Integration tests (`pytest -m integration`) and live DB verification cannot run without PostgreSQL or SQLite/Docker availability; multi-season FastF1 telemetry caching could exhaust disk. | Start/verify PostgreSQL for integration runs (or support CI/Docker PostgreSQL + on-demand telemetry without persisting huge telemetry caches unless requested); keep raw data/cache bounded. |

---

## P1 — Important Architectural Improvements

| ID | Area | Finding | Impact | Remediation |
|---|---|---|---|---|
| **TD-07** | Package Structure | Current package namespace is `src/f1i/` (flat 12-file layout), whereas the target architecture specifies `src/f1_intelligence/` with `config/`, `database/`, `ingestion/`, `data/`, `analytics/`, `features/`, `ml/`, `simulation/`, `ai/`, `services/`. | Flat layout becomes cluttered as ML, simulation, API, and AI modules are added. | Incrementally introduce `src/f1_intelligence/` modules and keep `src/f1i/` compatibility shims (and `f1i` CLI entry point) until migration is complete. |
| **TD-08** | Historical Data Completeness | `jolpica_driver_standings` only stores the latest round snapshot per season (`after_round = max`), preventing round-by-round championship progression charts unless computed from race results or fetched per round. | Season Overview cannot show round-by-round points progression accurately. | Derive cumulative driver & constructor points progression in dbt (`int_championship_progression` / `mart_championship_progression`) from `stg_results` (plus constructor standings/sprint handling where available). |
| **TD-09** | Missing Telemetry, Pit Stops, SC/VSC, Weather | `fastf1_loader.py` sets `telemetry=False, weather=False, messages=False` and does not extract pit-stop durations or race-control SC/VSC messages. | Blocks Telemetry page, Pit Loss model, Safety Car simulation, and track-condition ML features. | Add on-demand telemetry loader (cached/bounded), plus structured extraction of pit-stop events, track-status intervals (SC/VSC/Red Flag), and session weather summaries. |
| **TD-10** | Pipeline Process State | `pipeline.run_dbt()` mutates `os.environ` in-process to pass DB credentials to `dbtRunner`. | Side-effect on global process environment; risky in multi-threaded or API contexts. | Pass scoped environment or explicit dbt programmatic target/env restoration via `try/finally`. |
| **TD-11** | FastF1 Driver Join Fragility | `mart_laps.sql` and `mart_race_pace.sql` join FastF1 `driver` (3-letter code) to Jolpica `driver_code`. Historical/reserve drivers without matching `driver_code` (or NULL `driver_code` in older Ergast data) produce unmatched `NULL` `driver_name` / `finish_position`. | Silent join drops or partial rows in pace and lap marts. | Add fallback matching (`driver_number` + season/team or normalized code mapping) and a dbt relationship/coverage check surfacing unmatched rows. |
| **TD-12** | Test Coverage Gaps | `tests/` has 0 unit tests for `storage.py`, `pipeline.ingest_season`, `fastf1_loader.normalise_laps`, `app/` rendering offline, ML, simulation, API, or AI tools; `test_app.py` only runs as an integration test requiring live DB. | Regressions in DB writes, normalization, or UI pages go undetected in offline CI. | Add unit & integration tests per module (`tests/unit`, `tests/integration`, `tests/data_quality`, `tests/ml`, `tests/simulation`, `tests/ai`). |

---

## P2 — Enhancements and Optimizations

| ID | Area | Finding | Impact | Remediation |
|---|---|---|---|---|
| **TD-13** | Dashboard UX & Palette | `.streamlit/config.toml` uses `#0f1117` / `#1a1d26` and single-page tabs instead of the target cockpit palette (`#0B0F14`, `#151B23`, `#1C2530`, `#F3F4F6`, `#9CA3AF`, `#E10600`) and 8 dedicated pages. | Limits information density, telemetry inspection, simulation interactivity, and portfolio polish. | Upgrade `.streamlit/config.toml`, add `app/assets/` CSS, `app/components/`, and 8 structured pages under `app/pages/`. |
| **TD-14** | FastF1 Re-ingest | Local FastF1 raw data lacks 2020, 2023, 2024, 2026 (only 2021, 2022, 2025 R1–R3 are present). | Limits multi-season ML backtesting sample locally unless ingested or tested with rich synthetic/cached fixtures. | Support graceful partial-season operation AND ingest additional seasons when network/auth/disk permits. |
| **TD-15** | Documentation | Missing `docs/data_dictionary/`, `docs/model_cards/`, `docs/adr/`, `docs/api/`, `docs/screenshots/`, and comprehensive portfolio `README.md`. | Reduces reproducibility and portfolio readiness. | Author complete documentation alongside each delivered phase. |

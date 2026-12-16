# F1 Intelligence 2.0

Strategic analytics, machine learning, counterfactual race strategy simulation, and tool-grounded AI engineering platform for Formula 1.

> **Disclaimer:** Unofficial, non-commercial portfolio project. Not affiliated with Formula 1 companies. F1, FORMULA ONE, GRAND PRIX and related marks are trademarks of Formula One Licensing B.V.

---

## Architecture

```mermaid
flowchart LR
    J[Jolpica-F1 API] --> RAW[(data/raw + PostgreSQL raw)]
    F[FastF1 Timing] --> RAW
    RAW --> DBT[dbt staging -> intermediate -> marts]
    DBT --> SVC[WarehouseService]
    SVC --> ST[Streamlit 8-Page Cockpit]
    SVC --> API[FastAPI REST Backend]
    SVC --> AI[AI Race Engineer 2.0]
    RAW --> FE[Leakage-Safe Features & ML]
    FE --> API
    FE --> AI
    SVC --> SIM[Monte Carlo Strategy Simulator]
    SIM --> ST
    SIM --> API
    SIM --> AI
```

## Key Capabilities

1. **ELT Data Engineering & Quality (`src/f1_intelligence/ingestion`, `dbt/`):**
   - Idempotent Jolpica-F1 & FastF1 ingestion with `raw.ingestion_runs` manifest and Pandera schema contracts.
   - dbt `staging`, `intermediate`, and `marts` layers with automated schema & singular data tests (`docs/data_dictionary/DATA_DICTIONARY.md`).
2. **8-Page Dark Motorsport Cockpit (`app/`):**
   - `01_Season_Overview`, `02_Race_Analysis`, `03_Driver_Comparison`, `04_Telemetry`, `05_Tyre_Analysis`, `06_Strategy_Simulator`, `07_ML_Predictions`, `08_AI_Race_Engineer`.
3. **Chronological ML Pipeline (`src/f1_intelligence/features`, `src/f1_intelligence/ml`):**
   - Strictly shifted pre-race/pre-lap features (`assert_temporal_integrity`) for Model A (Lap Time), Model B (Tyre Degradation), and Model C (Finishing Tier Probabilities).
   - Documented metrics & limitations in [`docs/model_cards/MODEL_CARDS.md`](docs/model_cards/MODEL_CARDS.md).
4. **Counterfactual Monte Carlo Strategy Simulator (`src/f1_intelligence/simulation`):**
   - Common Random Numbers across candidate pit strategies, green vs SC/VSC pit-loss regimes, pit-window sensitivity sweeps, and leakage-free historical backtesting.
5. **Tool-Grounded AI Race Engineer 2.0 (`src/f1_intelligence/ai`):**
   - 8 typed analytical tools, numeric grounding verification (`verify_numeric_grounding`), and offline deterministic synthesis fallback.
6. **FastAPI Backend & Docker Stack (`api/`, `Dockerfile`, `docker-compose.yml`):**
   - Typed REST API with OpenAPI docs (`/docs`), health checks, and full-stack Compose setup (`postgres`, `api`, `dashboard`).

---

## Quickstart

Requirements: Python 3.12 or 3.13, [`uv`](https://docs.astral.sh/uv/), Git, and PostgreSQL 17 (Docker or native).

```bash
# 1. Install locked dependencies
uv sync

# 2. Configure environment
cp .env.example .env

# 3. Start PostgreSQL (or full stack: `docker compose up -d`)
docker compose up -d postgres

# 4. Verify environment, ingest data, build dbt warehouse, train ML models
uv run f1i doctor
uv run f1i ingest --season 2025 --rounds 1-3
uv run f1i build
uv run f1i train --version latest

# 5. Launch Streamlit cockpit or FastAPI backend
uv run f1i app
uv run f1i api
```

## Verification

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

## Documentation
- [`ROADMAP.md`](ROADMAP.md) — Phase-by-phase engineering plan & status
- [`docs/IMPLEMENTATION_LOG.md`](docs/IMPLEMENTATION_LOG.md) — Detailed engineering changelog
- [`docs/architecture/`](docs/architecture/) — Current state & target architecture
- [`docs/adr/`](docs/adr/) — Architecture Decision Records
- [`docs/api/API_REFERENCE.md`](docs/api/API_REFERENCE.md) — REST API endpoints
- [`docs/model_cards/MODEL_CARDS.md`](docs/model_cards/MODEL_CARDS.md) — ML benchmarks & limitations
- [`docs/data_dictionary/DATA_DICTIONARY.md`](docs/data_dictionary/DATA_DICTIONARY.md) — Warehouse tables & lineage
- [`docs/metrics.md`](docs/metrics.md) — Analytical metric definitions

## License
Code: [MIT](LICENSE). Public F1 data subject to Jolpica-F1 (CC BY-NC-SA 4.0, non-commercial) and FastF1 terms.

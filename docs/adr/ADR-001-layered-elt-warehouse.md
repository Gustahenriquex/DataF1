# ADR-001: Layered ELT Warehouse with PostgreSQL & dbt

- **Status:** Accepted
- **Context:** Formula 1 timing and standings come from two heterogeneous public sources (Jolpica-F1 REST/JSON and FastF1 Parquet/live-timing).
- **Decision:** Store immutable source payloads in `data/raw` and PostgreSQL `raw` schema with an `ingestion_runs` manifest, then transform via dbt into `staging` views, `intermediate` models, and `marts` tables, accessed through a single framework-agnostic `WarehouseService`.
- **Consequences:** Full lineage, idempotent per-session backfills, and identical analytical numbers across Streamlit, FastAPI, and AI Race Engineer tools.

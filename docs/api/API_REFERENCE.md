# F1 Intelligence 2.0 — API Reference

Interactive OpenAPI documentation is served at `/docs` (Swagger UI) and `/redoc` when running `uv run f1i api` or `uvicorn api.main:app`.

## Health
- `GET /health` — Service status, environment, and PostgreSQL connectivity check.

## Warehouse & Analytics (`/api/v1`)
- `GET /api/v1/seasons` — Available seasons in descending order.
- `GET /api/v1/races?season=2025` — Grand Prix calendar with FastF1 lap-data availability flags.
- `GET /api/v1/races/{season}/{round}/results` — Classified official race results.
- `GET /api/v1/races/{season}/{round}/pace` — Per-driver clean-lap race pace metrics.
- `GET /api/v1/races/{season}/{round}/stints` — Tyre stints and compound summary.
- `GET /api/v1/races/{season}/{round}/pit-stops` — Pit-stop loss analysis (green vs SC/VSC).
- `GET /api/v1/races/{season}/{round}/tyre-degradation?fuel_correction=0.055` — Fuel-corrected compound and stint degradation slopes.
- `GET /api/v1/standings/drivers/{season}` — Driver championship standings.
- `GET /api/v1/standings/constructors/{season}` — Constructor championship standings.

## Machine Learning, Simulation & AI (`/api/v1`)
- `GET /api/v1/ml/evaluation` — Chronological evaluation report (`evaluation_report.json`).
- `POST /api/v1/ml/predict/lap-time` — Model A lap-time prediction with empirical 90% interval.
- `POST /api/v1/strategy/simulate` — Data-calibrated counterfactual Monte Carlo strategy comparison.
- `POST /api/v1/ai/ask` — Tool-grounded AI Race Engineer 2.0 query with provenance & grounding check.

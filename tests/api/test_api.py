"""FastAPI endpoint tests using TestClient and seeded offline services."""

from __future__ import annotations

from api.dependencies import (
    get_ai_engineer,
    get_app_settings,
    get_ml_service,
    get_warehouse_service,
)
from api.main import create_app
from fastapi.testclient import TestClient
from tests.ml.test_ml_pipeline import _synthetic_multi_race_data
from tests.unit.test_warehouse_service import _seeded_service

from f1_intelligence.ai import AIRaceEngineer
from f1_intelligence.config import Settings
from f1_intelligence.ml import MLInferenceService, run_training_pipeline


def _test_client(settings: Settings, *, with_ml: bool = False) -> TestClient:
    svc = _seeded_service()
    if with_ml:
        res_df, laps_df = _synthetic_multi_race_data()
        run_training_pipeline(
            settings, results_df=res_df, laps_df=laps_df, version_tag="latest", random_state=42
        )
    ml_svc = MLInferenceService.from_settings(settings)
    engineer = AIRaceEngineer(svc, settings, toolkit=None)

    app = create_app()
    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_warehouse_service] = lambda: svc
    app.dependency_overrides[get_ml_service] = lambda: ml_svc
    app.dependency_overrides[get_ai_engineer] = lambda: engineer
    return TestClient(app)


def test_health_and_warehouse_endpoints(settings: Settings) -> None:
    client = _test_client(settings)

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["database_connected"] is True

    r_races = client.get("/api/v1/races", params={"season": 2025})
    assert r_races.status_code == 200
    assert len(r_races.json()) >= 1

    r_res = client.get("/api/v1/races/2025/1/results")
    assert r_res.status_code == 200
    assert r_res.json()[0]["driver_code"] == "NOR"

    r_deg = client.get("/api/v1/races/2025/1/tyre-degradation")
    assert r_deg.status_code == 200
    assert "compounds" in r_deg.json()

    r_404 = client.get("/api/v1/races/1999/1/results")
    assert r_404.status_code == 404


def test_strategy_ai_and_ml_endpoints(settings: Settings) -> None:
    client = _test_client(settings, with_ml=True)

    r_sim = client.post(
        "/api/v1/strategy/simulate",
        json={
            "season": 2025,
            "round": 1,
            "strategies": [
                {"name": "1-Stop", "compounds": ["MEDIUM", "HARD"], "pit_laps": [3]},
                {"name": "2-Stop", "compounds": ["SOFT", "MEDIUM", "HARD"], "pit_laps": [2, 4]},
            ],
            "sc_mode": "none",
            "n_simulations": 40,
            "seed": 42,
        },
    )
    assert r_sim.status_code == 200
    assert "recommended_strategy" in r_sim.json()

    r_ai = client.post(
        "/api/v1/ai/ask",
        json={"question": "Who won 2025 Round 1?", "season": 2025, "round": 1},
    )
    assert r_ai.status_code == 200
    assert r_ai.json()["grounding_verified"] is True

    r_ml = client.post(
        "/api/v1/ml/predict/lap-time",
        json={"compound": "SOFT", "tyre_age": 8, "race_phase": 0.4},
    )
    assert r_ml.status_code == 200
    assert "predicted_lap_time_s" in r_ml.json()


def test_ml_endpoint_returns_503_when_artifacts_missing(settings: Settings) -> None:
    client = _test_client(settings, with_ml=False)
    r_ml = client.post(
        "/api/v1/ml/predict/lap-time",
        json={"compound": "SOFT", "tyre_age": 8, "race_phase": 0.4},
    )
    assert r_ml.status_code == 503

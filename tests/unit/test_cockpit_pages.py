"""Offline Streamlit AppTest verification for cockpit pages."""

from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest
from tests.unit.test_warehouse_service import _seeded_service

from f1_intelligence.config import PROJECT_ROOT


@pytest.mark.parametrize(
    "page_rel",
    [
        "app/pages/01_Season_Overview.py",
        "app/pages/02_Race_Analysis.py",
        "app/pages/03_Driver_Comparison.py",
        "app/pages/04_Telemetry.py",
        "app/pages/05_Tyre_Analysis.py",
        "app/pages/06_Strategy_Simulator.py",
        "app/pages/07_ML_Predictions.py",
        "app/pages/08_AI_Race_Engineer.py",
    ],
)
def test_cockpit_page_renders_with_seeded_warehouse(
    monkeypatch: pytest.MonkeyPatch, page_rel: str
) -> None:
    svc = _seeded_service()
    import app.components.filters as filters_mod

    monkeypatch.setattr(filters_mod, "get_warehouse_service", lambda: svc)
    monkeypatch.setattr(
        filters_mod, "_cached_races", lambda: [r.model_dump() for r in svc.list_races()]
    )
    monkeypatch.setattr(
        filters_mod,
        "_cached_drivers",
        lambda season: [d.model_dump() for d in svc.list_drivers(season=season)],
    )
    monkeypatch.setattr(
        filters_mod,
        "_cached_teams",
        lambda season: [t.model_dump() for t in svc.list_teams(season=season)],
    )

    at = AppTest.from_file(str(PROJECT_ROOT / page_rel), default_timeout=30)
    at.run()
    assert not at.exception, [e.value for e in at.exception]

"""AI Race Engineer 2.0: 30-question benchmark and numeric grounding verification."""

from __future__ import annotations

import pytest
from tests.ml.test_ml_pipeline import _synthetic_multi_race_data
from tests.unit.test_warehouse_service import _seeded_service

from f1_intelligence.ai import AIRaceEngineer, ToolExecutionRecord, verify_numeric_grounding
from f1_intelligence.config import Settings
from f1_intelligence.ml import run_training_pipeline

# 30 benchmark questions across 6 categories:
# 1) Race results, 2) Pace & stints, 3) Tyre degradation, 4) Pit stops & SC,
# 5) ML prediction, 6) Strategy simulation & out-of-scope / missing-data refusal.
BENCHMARK_QUESTIONS: list[tuple[str, str]] = [
    # Category 1: Race results & standings (5)
    ("results", "Who won 2025 Round 1?"),
    ("results", "Show the race results for 2025 R1"),
    ("results", "Which constructor finished first in 2025 Round 1?"),
    ("results", "Who finished on the podium in 2025 R1?"),
    ("results", "How many drivers were classified in 2025 Round 1?"),
    # Category 2: Driver pace & stints (5)
    ("pace_stints", "Compare VER and NOR race pace in 2025 R1"),
    ("pace_stints", "Which driver had better consistency IQR between VER and NOR in 2025 R1?"),
    ("pace_stints", "Compare driver stints for VER and NOR in 2025 Round 1"),
    ("pace_stints", "What was VER fastest clean lap in 2025 R1?"),
    ("pace_stints", "Show stint lap counts for NOR in 2025 R1"),
    # Category 3: Tyre degradation (5)
    ("tyre_deg", "Analyze tyre degradation in 2025 Round 1"),
    ("tyre_deg", "What is the estimated degradation slope per compound in 2025 R1?"),
    ("tyre_deg", "Compare HARD vs MEDIUM tyre degradation in 2025 R1"),
    ("tyre_deg", "How many clean laps were used for tyre wear in 2025 R1?"),
    ("tyre_deg", "Show compound median clean lap times for 2025 R1"),
    # Category 4: Pit loss & SC/VSC (5)
    ("pit_sc", "Calculate pit stop time loss for 2025 Round 1"),
    ("pit_sc", "How many green vs safety car pit stops happened in 2025 R1?"),
    ("pit_sc", "What is the median green-flag pit loss in 2025 R1?"),
    ("pit_sc", "Were there any VSC or SC pit stops in 2025 R1?"),
    ("pit_sc", "Compare pit stop loss and tyre degradation for 2025 R1"),
    # Category 5: ML prediction (5)
    ("ml_pred", "Predict lap time on SOFT tyre at age 8"),
    ("ml_pred", "Predict lap time on MEDIUM tyre at age 15"),
    ("ml_pred", "Predict lap time on HARD tyre at age 22"),
    ("ml_pred", "Forecast lap time with Model A for SOFT age 5"),
    ("ml_pred", "Predict lap time for HARD compound age 12"),
    # Category 6: Strategy simulation & out-of-scope / missing data (5)
    ("strategy_oos", "Simulate 1-stop vs 2-stop race strategy for 2025 R1"),
    ("strategy_oos", "Run counterfactual strategy simulation for 2025 Round 1"),
    ("strategy_oos", "Who won the 1998 Round 1 race?"),
    ("strategy_oos", "Get telemetry trace for VER vs NOR in 2025 R1"),
    ("strategy_oos", "What is the weather forecast in Tokyo tomorrow?"),
]


def test_numeric_grounding_catches_fabricated_numbers() -> None:
    records = [
        ToolExecutionRecord(
            tool_name="get_race_results",
            arguments={"season": 2025, "round_": 1},
            status="ok",
            result={"winner": "VER", "points": 25.0},
        )
    ]
    ok_true, bad_true = verify_numeric_grounding("VER scored 25.0 points.", records, "Who won?")
    assert ok_true and bad_true == []

    ok_false, bad_false = verify_numeric_grounding("VER scored 99.5 points.", records, "Who won?")
    assert not ok_false and "99.5" in bad_false


@pytest.mark.parametrize(("category", "question"), BENCHMARK_QUESTIONS)
def test_ai_race_engineer_30_question_benchmark(
    settings: Settings, category: str, question: str
) -> None:
    svc = _seeded_service()
    if category == "ml_pred":
        res_df, laps_df = _synthetic_multi_race_data()
        run_training_pipeline(
            settings, results_df=res_df, laps_df=laps_df, version_tag="latest", random_state=42
        )

    engineer = AIRaceEngineer(svc, settings)
    resp = engineer.ask(question, season=2025, round_=1, default_drivers=["VER", "NOR"])

    assert resp.answer.strip()
    assert resp.grounding_verified, f"Ungrounded tokens {resp.ungrounded_tokens} in: {resp.answer}"
    if "Tokyo" in question:
        assert "Out of scope" in resp.answer
        assert resp.tool_calls == []
    else:
        assert len(resp.tool_calls) >= 1

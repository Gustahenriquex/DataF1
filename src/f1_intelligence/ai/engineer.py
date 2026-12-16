"""Grounded AI Race Engineer 2.0 orchestrator (LLM-backed or deterministic offline)."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx
from pydantic import BaseModel, Field

from f1_intelligence.ai.grounding import verify_numeric_grounding
from f1_intelligence.ai.tools import RaceEngineerToolkit, ToolExecutionRecord
from f1_intelligence.config.settings import Settings
from f1_intelligence.services import WarehouseService

_F1_KEYWORDS = (
    "race",
    "result",
    "win",
    "won",
    "winner",
    "round",
    "podium",
    "pace",
    "lap",
    "stint",
    "tyre",
    "tire",
    "degradation",
    "compound",
    "soft",
    "medium",
    "hard",
    "pit",
    "safety car",
    "sc",
    "vsc",
    "telemetry",
    "speed",
    "throttle",
    "predict",
    "strategy",
    "undercut",
    "overcut",
    "driver",
    "constructor",
    "standings",
    "f1",
    "grand prix",
    "gp",
)


class EngineerResponse(BaseModel):
    """Structured, auditable AI Race Engineer response."""

    question: str
    answer: str
    mode: str
    tool_calls: list[ToolExecutionRecord] = Field(default_factory=list)
    grounding_verified: bool = True
    ungrounded_tokens: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class AIRaceEngineer:
    """Routes F1 questions to typed analytical tools and synthesizes grounded answers."""

    def __init__(
        self,
        service: WarehouseService,
        settings: Settings,
        toolkit: RaceEngineerToolkit | None = None,
    ) -> None:
        self._service = service
        self._settings = settings
        self._toolkit = toolkit or RaceEngineerToolkit(service, settings)

    def _resolve_context(
        self,
        question: str,
        season: int | None,
        round_: int | None,
    ) -> tuple[int | None, int | None]:
        year_match = re.search(r"\b(19\d{2}|20\d{2})\b", question)
        resolved_season = int(year_match.group(1)) if year_match else season
        round_match = re.search(r"\b(?:round|r)\s*(\d{1,2})\b", question.lower())
        resolved_round = int(round_match.group(1)) if round_match else round_

        if resolved_season is None or resolved_round is None:
            races = self._service.list_races()
            if races:
                if resolved_season is None:
                    resolved_season = max(r.season for r in races)
                season_races = [r for r in races if r.season == resolved_season]
                if resolved_round is None and season_races:
                    with_laps = [r for r in season_races if r.has_lap_data]
                    resolved_round = with_laps[0].round if with_laps else season_races[0].round
        return resolved_season, resolved_round

    def _extract_drivers(self, question: str, default_drivers: list[str] | None) -> list[str]:
        codes = re.findall(r"\b([A-Z]{3})\b", question)
        ignore = {"F1", "VSC", "SC", "ML", "API", "GP", "IQR", "DRS", "RPM"}
        picked = [c for c in codes if c not in ignore]
        if picked:
            return picked[:4]
        return default_drivers or ["VER", "NOR"]

    def _is_f1_question(self, question: str) -> bool:
        q = question.lower()
        if any(kw in q for kw in _F1_KEYWORDS):
            return True
        return bool(re.search(r"\b[A-Z]{3}\b", question))

    def _plan_tools(
        self,
        question: str,
        season: int,
        round_: int,
        drivers: list[str],
    ) -> list[tuple[str, dict[str, Any]]]:
        q = question.lower()
        calls: list[tuple[str, dict[str, Any]]] = []

        if any(k in q for k in ("predict", "model a", "forecast lap")):
            comp = "SOFT" if "soft" in q else ("HARD" if "hard" in q else "MEDIUM")
            age_m = re.search(r"age\s*(\d{1,2})", q)
            tyre_age = float(age_m.group(1)) if age_m else 10.0
            calls.append(
                (
                    "predict_lap_time",
                    {"compound": comp, "tyre_age": tyre_age, "race_phase": 0.5},
                )
            )
        if any(k in q for k in ("strategy", "1-stop", "2-stop", "undercut", "simulate")):
            calls.append(
                (
                    "simulate_race_strategy",
                    {
                        "season": season,
                        "round_": round_,
                        "strategy_a_compounds": ["MEDIUM", "HARD"],
                        "strategy_a_pit_laps": [22],
                        "strategy_b_compounds": ["SOFT", "MEDIUM", "HARD"],
                        "strategy_b_pit_laps": [14, 34],
                        "sc_mode": "probabilistic",
                        "sc_probability": 0.35,
                        "n_simulations": 250,
                        "seed": 42,
                    },
                )
            )
        if any(k in q for k in ("pit", "pit loss", "pit stop", "safety car", "vsc")):
            calls.append(("calculate_pit_loss", {"season": season, "round_": round_}))
        if any(k in q for k in ("degrad", "tyre", "tire", "wear", "compound")):
            calls.append(("analyze_tyre_degradation", {"season": season, "round_": round_}))
        if any(k in q for k in ("stint",)):
            calls.append(
                ("compare_driver_stints", {"season": season, "round_": round_, "drivers": drivers})
            )
        if any(k in q for k in ("pace", "faster", "consistency", "iqr", "compare")):
            calls.append(
                ("get_driver_race_pace", {"season": season, "round_": round_, "drivers": drivers})
            )
        if any(k in q for k in ("telemetry", "throttle", "brake", "speed trace")):
            d_a = drivers[0] if len(drivers) >= 1 else "VER"
            d_b = drivers[1] if len(drivers) >= 2 else "NOR"
            calls.append(
                (
                    "get_driver_telemetry",
                    {"season": season, "round_": round_, "driver_a": d_a, "driver_b": d_b},
                )
            )
        if not calls or any(k in q for k in ("result", "win", "winner", "podium", "finish")):
            calls.append(("get_race_results", {"season": season, "round_": round_}))
        return calls

    def _synthesize_deterministic(self, records: list[ToolExecutionRecord]) -> str:
        sections: list[str] = []
        for rec in records:
            if rec.status != "ok":
                err = rec.result.get("error", "Data unavailable")
                sections.append(f"- **{rec.tool_name}** ({rec.status}): {err}")
                continue
            r = rec.result
            if rec.tool_name == "get_race_results":
                top3 = r.get("top_10", [])[:3]
                podium = ", ".join(
                    f"P{x['position']} {x['driver_code']} ({x['constructor']}, {x['points']} pts)"
                    for x in top3
                )
                sections.append(
                    f"**Race Results (Season {r['season']} Round {r['round']})**: "
                    f"{podium}. Classified drivers: {r['total_classified']}."
                )
            elif rec.tool_name == "get_driver_race_pace":
                parts = [
                    f"{d['driver']} median {d['median_lap_s']} s (IQR {d['iqr_lap_s']} s, "
                    f"fastest {d['fastest_lap_s']} s, {d['clean_laps']} clean laps)"
                    for d in r.get("drivers", [])
                ]
                sections.append("**Clean-Lap Race Pace**: " + "; ".join(parts) + ".")
            elif rec.tool_name == "compare_driver_stints":
                parts = [
                    f"{s['driver']} Stint {s['stint']} {s['compound']} "
                    f"(L{s['start_lap']}-L{s['end_lap']}, {s['lap_count']} laps)"
                    for s in r.get("stints", [])[:8]
                ]
                sections.append("**Stint Comparison**: " + "; ".join(parts) + ".")
            elif rec.tool_name == "analyze_tyre_degradation":
                parts = [
                    f"{c['compound']}: median {c['median_clean_lap_s']} s, "
                    f"slope {c['estimated_deg_s_per_lap']} s/lap ({c['n_clean_laps']} laps)"
                    for c in r.get("compounds", [])
                ]
                sections.append(
                    f"**Tyre Degradation (fuel corr {r['fuel_correction_s_per_lap']} s/lap)**: "
                    + "; ".join(parts)
                    + "."
                )
            elif rec.tool_name == "calculate_pit_loss":
                sections.append(
                    f"**Pit-Stop Loss**: total stops {r['total_pit_stops']} "
                    f"(green: {r['green_pit_stops']}, SC/VSC: {r['sc_vsc_pit_stops']}); "
                    f"median green loss {r['median_green_loss_s']} s, "
                    f"median SC/VSC loss {r['median_sc_vsc_loss_s']} s."
                )
            elif rec.tool_name == "get_driver_telemetry":
                sections.append(
                    f"**Telemetry ({r['driver_a']} vs {r['driver_b']})**: "
                    f"max speed {r['max_speed_a']} vs {r['max_speed_b']} km/h; "
                    f"channels={r['available_channels']}."
                )
            elif rec.tool_name == "predict_lap_time":
                comp = rec.arguments.get("compound", "MEDIUM")
                age = rec.arguments.get("tyre_age", 0)
                sections.append(
                    f"**Model A Lap-Time Prediction ({comp}, age {age})**: "
                    f"{r['predicted_lap_time_s']} s "
                    f"(empirical CI: {r['ci_90_low_s']} to {r['ci_90_high_s']} s)."
                )
            elif rec.tool_name == "simulate_race_strategy":
                strats = "; ".join(
                    f"{s['name']}: mean {s['mean_total_time_s']} s "
                    f"(P05 {s['p05_time_s']} s - P95 {s['p95_time_s']} s)"
                    for s in r.get("strategies", [])
                )
                sections.append(
                    f"**Monte Carlo Strategy Simulation ({r['total_laps']} laps)**: "
                    f"Recommended `{r['recommended_strategy']}`. {strats}."
                )
        return "\n\n".join(sections) if sections else "No analytical records were available."

    def _synthesize_with_llm(self, question: str, records: list[ToolExecutionRecord]) -> str | None:
        api_key = self._settings.llm_api_key.get_secret_value()
        if self._settings.llm_provider == "none" or not api_key:
            return None
        if self._settings.llm_provider != "openai":
            return None
        prompt = (
            "You are F1 Intelligence Race Engineer. Answer ONLY using exact numbers from the "
            "JSON tool outputs below. Never invent or round into new numbers.\n\n"
            f"Question: {question}\n\nTool Results:\n"
            f"{json.dumps([r.model_dump() for r in records])}"
        )
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": self._settings.llm_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.0,
                },
                timeout=self._settings.llm_timeout_seconds,
            )
            resp.raise_for_status()
            return str(resp.json()["choices"][0]["message"]["content"])
        except Exception:
            return None

    def ask(
        self,
        question: str,
        *,
        season: int | None = None,
        round_: int | None = None,
        default_drivers: list[str] | None = None,
    ) -> EngineerResponse:
        """Answer a Formula 1 question using validated tools and numeric grounding checks."""
        if not self._is_f1_question(question):
            return EngineerResponse(
                question=question,
                answer=(
                    "Out of scope: AI Race Engineer 2.0 only answers Formula 1 race, telemetry, "
                    "tyre, ML prediction, and strategy questions backed by the warehouse tools."
                ),
                mode="deterministic_grounded",
                tool_calls=[],
                grounding_verified=True,
                ungrounded_tokens=[],
                sources=[],
            )

        resolved_season, resolved_round = self._resolve_context(question, season, round_)
        if resolved_season is None or resolved_round is None:
            return EngineerResponse(
                question=question,
                answer="No race data is loaded in the warehouse yet to answer this query.",
                mode="deterministic_grounded",
                tool_calls=[],
                grounding_verified=True,
                sources=[],
            )

        drivers = self._extract_drivers(question, default_drivers)
        planned = self._plan_tools(question, resolved_season, resolved_round, drivers)
        records = [self._toolkit.dispatch(name, args) for name, args in planned]

        llm_answer = self._synthesize_with_llm(question, records)
        if llm_answer is not None:
            grounded, bad = verify_numeric_grounding(llm_answer, records, question)
            if grounded:
                return EngineerResponse(
                    question=question,
                    answer=llm_answer,
                    mode="llm_grounded",
                    tool_calls=records,
                    grounding_verified=True,
                    ungrounded_tokens=[],
                    sources=[r.tool_name for r in records],
                )

        answer = self._synthesize_deterministic(records)
        grounded, bad = verify_numeric_grounding(answer, records, question)
        return EngineerResponse(
            question=question,
            answer=answer,
            mode="deterministic_grounded",
            tool_calls=records,
            grounding_verified=grounded,
            ungrounded_tokens=bad,
            sources=[r.tool_name for r in records],
        )

"""Global sidebar selectors, service caching, and graceful availability states."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from f1_intelligence.config import Settings, get_settings
from f1_intelligence.exceptions import DatabaseUnavailableError
from f1_intelligence.services import WarehouseService


@dataclass(frozen=True)
class CockpitContext:
    """Resolved global sidebar selections passed to every dashboard page."""

    settings: Settings
    service: WarehouseService
    season: int
    round_: int | None
    race_name: str | None
    has_lap_data: bool
    selected_team: str
    selected_drivers: list[str]
    races_df: pd.DataFrame


@st.cache_resource
def get_warehouse_service() -> WarehouseService:
    """Cached process-wide `WarehouseService` instance."""
    return WarehouseService.from_settings(get_settings())


@st.cache_data(ttl=300)
def _cached_races() -> list[dict]:
    return [r.model_dump() for r in get_warehouse_service().list_races()]


@st.cache_data(ttl=300)
def _cached_drivers(season: int) -> list[dict]:
    return [d.model_dump() for d in get_warehouse_service().list_drivers(season=season)]


@st.cache_data(ttl=300)
def _cached_teams(season: int) -> list[dict]:
    return [t.model_dump() for t in get_warehouse_service().list_teams(season=season)]


def render_global_sidebar(*, require_laps: bool = False) -> CockpitContext:
    """Render consistent Season, Race, Team, and Driver selectors in the sidebar."""
    settings = get_settings()
    st.sidebar.markdown("### 🏁 F1 INTELLIGENCE 2.0")
    try:
        service = get_warehouse_service()
        races_records = _cached_races()
    except DatabaseUnavailableError as exc:
        st.error(
            f"Warehouse unavailable. Start PostgreSQL (`docker compose up -d postgres`) and run "
            f"`f1i ingest` + `f1i build`.\n\nDetails: {exc.message}"
        )
        st.stop()
    except Exception as exc:
        st.error(f"Unexpected error connecting to the warehouse: {exc}")
        st.stop()

    if not races_records:
        st.warning("No race data found in the warehouse. Run `f1i ingest` and `f1i build` first.")
        st.stop()

    races_df = pd.DataFrame(races_records)
    seasons = sorted(races_df["season"].unique().tolist(), reverse=True)
    season = int(st.sidebar.selectbox("Season", seasons, key="global_season"))

    season_races = races_df[races_df["season"] == season].sort_values("round")
    candidate_races = season_races[season_races["has_lap_data"]] if require_laps else season_races
    if candidate_races.empty and require_laps:
        st.sidebar.warning("No lap timing available for this season.")
        selected_race = None
    elif candidate_races.empty:
        selected_race = None
    else:
        race_items = list(candidate_races.itertuples(index=False))
        selected_race = st.sidebar.selectbox(
            "Grand Prix",
            race_items,
            key="global_race",
            format_func=lambda r: (
                f"R{r.round:02d} · {r.race_name}" + (" [Laps]" if r.has_lap_data else " [Results]")
            ),
        )

    teams_df = pd.DataFrame(_cached_teams(season))
    team_names = ["All Teams"] + (
        sorted(teams_df["constructor_name"].dropna().unique().tolist())
        if not teams_df.empty
        else []
    )
    selected_team = st.sidebar.selectbox("Team Filter", team_names, key="global_team")

    drivers_df = pd.DataFrame(_cached_drivers(season))
    if not drivers_df.empty and selected_team != "All Teams":
        drivers_df = drivers_df[drivers_df["constructor_name"] == selected_team]
    driver_codes = (
        sorted(drivers_df["driver_code"].dropna().unique().tolist()) if not drivers_df.empty else []
    )
    selected_drivers = st.sidebar.multiselect(
        "Drivers",
        driver_codes,
        default=driver_codes[:4],
        key="global_drivers",
    )

    st.sidebar.divider()
    if selected_race is not None:
        badge = "Laps + Results" if selected_race.has_lap_data else "Results only (no FastF1 laps)"
        st.sidebar.caption(f"Data availability: **{badge}**")
    st.sidebar.caption(
        "Unofficial portfolio platform. Data: Jolpica-F1 (CC BY-NC-SA 4.0) & FastF1."
    )

    return CockpitContext(
        settings=settings,
        service=service,
        season=season,
        round_=int(selected_race.round) if selected_race is not None else None,
        race_name=str(selected_race.race_name) if selected_race is not None else None,
        has_lap_data=bool(selected_race.has_lap_data) if selected_race is not None else False,
        selected_team=selected_team,
        selected_drivers=selected_drivers,
        races_df=season_races,
    )

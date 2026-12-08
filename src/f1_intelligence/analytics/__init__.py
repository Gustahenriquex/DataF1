"""Pure-Python Formula 1 race analytics calculations (framework-agnostic)."""

from f1_intelligence.analytics.pit_stops import PitStopSummary, analyze_pit_stops
from f1_intelligence.analytics.race_pace import (
    DriverComparisonMetrics,
    compare_drivers,
    compute_lap_delta,
    extract_safety_car_laps,
)
from f1_intelligence.analytics.telemetry import TelemetryComparison, compare_driver_telemetry
from f1_intelligence.analytics.tyre_degradation import (
    DEFAULT_FUEL_CORRECTION_S_PER_LAP,
    CompoundDegradationEstimate,
    StintDegradationEstimate,
    analyze_tyre_degradation,
)

__all__ = [
    "DEFAULT_FUEL_CORRECTION_S_PER_LAP",
    "CompoundDegradationEstimate",
    "DriverComparisonMetrics",
    "PitStopSummary",
    "StintDegradationEstimate",
    "TelemetryComparison",
    "analyze_pit_stops",
    "analyze_tyre_degradation",
    "compare_driver_telemetry",
    "compare_drivers",
    "compute_lap_delta",
    "extract_safety_car_laps",
]

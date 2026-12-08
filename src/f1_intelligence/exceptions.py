"""Domain exception hierarchy shared across services, ingestion, ML, AI, and API."""

from __future__ import annotations


class F1IntelligenceError(Exception):
    """Base exception for all F1 Intelligence domain errors."""

    def __init__(self, message: str, *, code: str = "f1i_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class ConfigurationError(F1IntelligenceError):
    """Raised when required configuration or environment settings are invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="configuration_error")


class DatabaseUnavailableError(F1IntelligenceError):
    """Raised when the analytical warehouse cannot be reached or is uninitialized."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="database_unavailable")


class DataNotFoundError(F1IntelligenceError):
    """Raised when requested race, season, driver, or telemetry data does not exist."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="data_not_found")


class DataValidationError(F1IntelligenceError):
    """Raised when ingested or analytical records violate schema/domain contracts."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="data_validation_error")


class IngestionError(F1IntelligenceError):
    """Raised when an upstream data source (Jolpica / FastF1) fails fatally."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="ingestion_error")


class ModelNotAvailableError(F1IntelligenceError):
    """Raised when a predictive model artifact has not been trained or cannot be loaded."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="model_not_available")


class SimulationError(F1IntelligenceError):
    """Raised when strategy simulation inputs or calibration parameters are invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="simulation_error")


class ToolExecutionError(F1IntelligenceError):
    """Raised when an AI Race Engineer analytical tool rejects input or fails safely."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="tool_execution_error")

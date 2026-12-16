"""FastAPI dependency providers backed by typed core services."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from f1_intelligence.ai import AIRaceEngineer
from f1_intelligence.config import Settings, get_settings
from f1_intelligence.ml import MLInferenceService
from f1_intelligence.services import WarehouseService


def get_app_settings() -> Settings:
    """Provide application settings."""
    return get_settings()


@lru_cache(maxsize=1)
def _cached_warehouse_service() -> WarehouseService:
    return WarehouseService.from_settings(get_settings())


def get_warehouse_service() -> WarehouseService:
    """Provide `WarehouseService` instance."""
    return _cached_warehouse_service()


def get_ml_service(settings: Settings = Depends(get_app_settings)) -> MLInferenceService:
    """Provide `MLInferenceService` bound to configured models directory."""
    return MLInferenceService.from_settings(settings)


def get_ai_engineer(
    service: WarehouseService = Depends(get_warehouse_service),
    settings: Settings = Depends(get_app_settings),
) -> AIRaceEngineer:
    """Provide `AIRaceEngineer` instance."""
    return AIRaceEngineer(service, settings)

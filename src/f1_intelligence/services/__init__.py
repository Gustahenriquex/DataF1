"""Framework-agnostic domain services shared by Dashboard, FastAPI, CLI, and AI tools."""

from f1_intelligence.services.warehouse_service import WarehouseService

__all__ = ["WarehouseService"]

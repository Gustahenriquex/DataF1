"""Backward-compatibility shim for `f1_intelligence.database`."""

from f1_intelligence.database import RAW_SCHEMA, get_engine, replace_partition

__all__ = ["RAW_SCHEMA", "get_engine", "replace_partition"]

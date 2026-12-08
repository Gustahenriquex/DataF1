"""Backward-compatibility shim for `f1_intelligence.ingestion.jolpica`."""

import sys

import f1_intelligence.ingestion.jolpica as _impl

sys.modules[__name__] = _impl

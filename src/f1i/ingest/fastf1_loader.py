"""Backward-compatibility shim for `f1_intelligence.ingestion.fastf1_loader`."""

import sys

import f1_intelligence.ingestion.fastf1_loader as _impl

sys.modules[__name__] = _impl

"""Backward-compatibility shim for `f1_intelligence.ingestion.pipeline`."""

import sys

import f1_intelligence.ingestion.pipeline as _impl

sys.modules[__name__] = _impl

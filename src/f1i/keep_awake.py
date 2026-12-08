"""Backward-compatibility shim for `f1_intelligence.ingestion.keep_awake`."""

import sys

import f1_intelligence.ingestion.keep_awake as _impl

sys.modules[__name__] = _impl

"""Backward-compatibility shim for `f1_intelligence.data.laps`."""

import sys

import f1_intelligence.data.laps as _impl

sys.modules[__name__] = _impl

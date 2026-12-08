"""Backward-compatibility shim for `f1_intelligence.doctor`."""

import sys

import f1_intelligence.doctor as _impl

sys.modules[__name__] = _impl

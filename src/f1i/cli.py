"""Backward-compatibility shim for `f1_intelligence.cli`."""

import sys

import f1_intelligence.cli as _impl

sys.modules[__name__] = _impl

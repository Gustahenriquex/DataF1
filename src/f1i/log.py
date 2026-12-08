"""Backward-compatibility shim for `f1_intelligence.config.logging`."""

import sys

import f1_intelligence.config.logging as _impl

sys.modules[__name__] = _impl

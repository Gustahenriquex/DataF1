"""Backward-compatibility shim for `f1_intelligence.config.settings`."""

import sys

import f1_intelligence.config.settings as _impl

sys.modules[__name__] = _impl

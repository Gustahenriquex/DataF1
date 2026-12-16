"""F1 Intelligence — strategic analytics, ML, simulation, and AI platform for Formula 1."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("f1-intelligence")
except PackageNotFoundError:  # running from a source tree without installation
    __version__ = "0.1.0+unknown"

__all__ = ["__version__"]

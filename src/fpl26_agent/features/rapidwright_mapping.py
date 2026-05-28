"""Compatibility facade for RapidWright candidate-group enrichment."""

from __future__ import annotations

from fpl26_agent.features.enrichment.rapidwright_mapping import *  # noqa: F401,F403

__all__ = [
    name for name in globals() if not name.startswith("_") and name != "annotations"
]

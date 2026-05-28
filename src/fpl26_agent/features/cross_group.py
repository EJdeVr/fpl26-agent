"""Compatibility facade for cross-group enrichment evidence."""

from __future__ import annotations

from fpl26_agent.features.enrichment.cross_group import *  # noqa: F401,F403

__all__ = [
    name for name in globals() if not name.startswith("_") and name != "annotations"
]

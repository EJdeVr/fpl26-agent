"""Compatibility facade for derived evidence flags."""

from __future__ import annotations

from fpl26_agent.features.views.derived_flags_view import *  # noqa: F401,F403

__all__ = [
    name for name in globals() if not name.startswith("_") and name != "annotations"
]

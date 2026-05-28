"""Path-group stage and creation modules."""

from __future__ import annotations

from typing import Any


__all__ = [
    "cheap_resolve_generated_path_groups",
    "export_failing_seed_pool",
    "extract_path_group_branches",
    "render_generated_path_group_tcl",
    "render_generated_path_groups_tcl",
]


def __getattr__(name: str) -> Any:
    if name == "export_failing_seed_pool":
        from fpl26_agent.features.path_groups.seed_pool import export_failing_seed_pool

        return export_failing_seed_pool
    if name == "extract_path_group_branches":
        from fpl26_agent.features.path_groups.branch_extraction import (
            extract_path_group_branches,
        )

        return extract_path_group_branches
    if name in {
        "cheap_resolve_generated_path_groups",
        "render_generated_path_group_tcl",
        "render_generated_path_groups_tcl",
    }:
        from fpl26_agent.features.path_groups import generated_tcl

        return getattr(generated_tcl, name)
    raise AttributeError(name)

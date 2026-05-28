"""Generated path-group Tcl stage wrappers."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fpl26_agent.features import vivado_path_groups as _vivado_path_groups


GENERATED_PATH_GROUP_RESOLUTION_SCHEMA = (
    _vivado_path_groups.GENERATED_PATH_GROUP_RESOLUTION_SCHEMA
)
GENERATED_PATH_GROUP_TCL_SCHEMA = _vivado_path_groups.GENERATED_PATH_GROUP_TCL_SCHEMA
GeneratedPathGroupResolutionExport = (
    _vivado_path_groups.GeneratedPathGroupResolutionExport
)
GeneratedPathGroupTcl = _vivado_path_groups.GeneratedPathGroupTcl
GeneratedPathGroupTclExport = _vivado_path_groups.GeneratedPathGroupTclExport


def render_generated_path_group_tcl(
    group: Mapping[str, Any],
) -> GeneratedPathGroupTcl:
    return _vivado_path_groups.render_generated_path_group_tcl(group)


def render_generated_path_groups_tcl(
    path_group_artifact: Mapping[str, Any] | Any,
) -> GeneratedPathGroupTclExport:
    return _vivado_path_groups.render_generated_path_groups_tcl(
        path_group_artifact
    )


def cheap_resolve_generated_path_groups(
    vivado_session: Any,
    generated_tcl_export: GeneratedPathGroupTclExport | Mapping[str, Any] | Any,
) -> GeneratedPathGroupResolutionExport:
    return _vivado_path_groups.cheap_resolve_generated_path_groups(
        vivado_session,
        generated_tcl_export,
    )


__all__ = [
    "GENERATED_PATH_GROUP_RESOLUTION_SCHEMA",
    "GENERATED_PATH_GROUP_TCL_SCHEMA",
    "GeneratedPathGroupResolutionExport",
    "GeneratedPathGroupTcl",
    "GeneratedPathGroupTclExport",
    "cheap_resolve_generated_path_groups",
    "render_generated_path_group_tcl",
    "render_generated_path_groups_tcl",
]

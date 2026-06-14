from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, Literal, TypeAlias

from fpl26_agent.recipes.physopt_timing_constraint import (
    normalize_temporary_setup_wns_target,
)


_FORBIDDEN_ACTION_REQUEST_FIELDS = {
    "checkpoint",
    "checkpoint_path",
    "generated_tcl",
    "params",
    "physopt_directive",
    "physopt_mode",
    "recipe_params",
    "target_path_group_ids",
    "vivado_path_groups",
    "vivado_tcl",
}


@dataclass(frozen=True)
class GetGlobalFeatures:
    kind: ClassVar[str] = "get_global_features"


@dataclass(frozen=True)
class GetRoutePressureFeatures:
    group_id: str
    expansion_tiles: int = 3
    window_size_tiles: tuple[int, int] | None = None
    max_regions: int | None = None
    kind: ClassVar[str] = "get_route_pressure_features"

    def __post_init__(self) -> None:
        object.__setattr__(self, "group_id", _group_id(self.group_id, "group_id"))
        if not isinstance(self.expansion_tiles, int) or isinstance(
            self.expansion_tiles,
            bool,
        ):
            raise ValueError("expansion_tiles must be an integer")
        if self.expansion_tiles < 0:
            raise ValueError("expansion_tiles must be non-negative")
        if self.window_size_tiles is not None:
            window_size = _positive_int_pair(
                self.window_size_tiles,
                field="window_size_tiles",
            )
            object.__setattr__(self, "window_size_tiles", window_size)
        if self.max_regions is not None:
            object.__setattr__(
                self,
                "max_regions",
                _positive_int(self.max_regions, field="max_regions"),
            )


@dataclass(frozen=True)
class ListPathGroups:
    kind: ClassVar[str] = "list_path_groups"


@dataclass(frozen=True)
class GetMostCriticalGroupFeatures:
    kind: ClassVar[str] = "get_most_critical_group_features"


@dataclass(frozen=True)
class GetPathGroupFeatures:
    group_id: str
    kind: ClassVar[str] = "get_path_group_features"

    def __post_init__(self) -> None:
        object.__setattr__(self, "group_id", _group_id(self.group_id, "group_id"))


@dataclass(frozen=True)
class GetOverlapSummaryWithGroupContext:
    kind: ClassVar[str] = "get_overlap_summary_with_group_context"


@dataclass(frozen=True)
class GetOverlapFeatures:
    left_group_id: str
    right_group_id: str
    kind: ClassVar[str] = "get_overlap_features"

    def __post_init__(self) -> None:
        left = _group_id(self.left_group_id, "left_group_id")
        right = _group_id(self.right_group_id, "right_group_id")
        if left == right:
            raise ValueError("left_group_id and right_group_id must differ")
        object.__setattr__(self, "left_group_id", left)
        object.__setattr__(self, "right_group_id", right)


@dataclass(frozen=True)
class GetRuntimeScope:
    group_ids: tuple[str, ...]
    kind: ClassVar[str] = "get_runtime_scope"

    def __post_init__(self) -> None:
        group_ids = _group_ids(self.group_ids, field="group_ids")
        if not group_ids:
            raise ValueError("group_ids must not be empty")
        object.__setattr__(self, "group_ids", group_ids)


@dataclass(frozen=True)
class GetLoadSplitOpportunities:
    group_ids: tuple[str, ...]
    families: tuple[str, ...] = ("high_fanout", "lut_spread", "critical_ff_fanout")
    max_candidates_per_group: int = 4
    max_paths_per_group: int = 500
    slack_window_ns: float = 0.25
    high_fanout_min: int = 100
    lut_spread_min_fanout: int = 16
    lut_spread_max_fanout: int = 80
    lut_spread_min_tiles: int = 24
    critical_ff_min_fanout: int = 3
    max_split_factor: int = 8
    lut_max_split_factor: int = 4
    critical_ff_max_split_factor: int = 4
    allow_control_nets: bool = False
    kind: ClassVar[str] = "get_load_split_opportunities"

    def __post_init__(self) -> None:
        object.__setattr__(self, "group_ids", _group_ids(self.group_ids, field="group_ids"))
        if not self.group_ids:
            raise ValueError("group_ids must not be empty")
        object.__setattr__(self, "families", _non_empty_string_tuple(self.families, field="families"))
        for field in (
            "max_candidates_per_group",
            "max_paths_per_group",
            "high_fanout_min",
            "lut_spread_min_fanout",
            "lut_spread_max_fanout",
            "lut_spread_min_tiles",
            "critical_ff_min_fanout",
            "max_split_factor",
            "lut_max_split_factor",
            "critical_ff_max_split_factor",
        ):
            object.__setattr__(self, field, _positive_int(getattr(self, field), field=field))
        object.__setattr__(self, "slack_window_ns", _non_negative_float(self.slack_window_ns, field="slack_window_ns"))
        object.__setattr__(self, "allow_control_nets", _bool(self.allow_control_nets, field="allow_control_nets"))


@dataclass(frozen=True)
class GetDetourMoveOpportunities:
    group_ids: tuple[str, ...]
    max_paths_per_group: int = 8
    min_detour_ratio: float = 1.0
    max_candidates_per_group: int = 8
    max_impacted_nets_per_cell: int = 16
    max_total_impacted_nets: int = 128
    max_net_loads: int = 128
    kind: ClassVar[str] = "get_detour_move_opportunities"

    def __post_init__(self) -> None:
        object.__setattr__(self, "group_ids", _group_ids(self.group_ids, field="group_ids"))
        if not self.group_ids:
            raise ValueError("group_ids must not be empty")
        for field in (
            "max_paths_per_group",
            "max_candidates_per_group",
            "max_impacted_nets_per_cell",
            "max_total_impacted_nets",
            "max_net_loads",
        ):
            object.__setattr__(self, field, _positive_int(getattr(self, field), field=field))
        object.__setattr__(self, "min_detour_ratio", _positive_float(self.min_detour_ratio, field="min_detour_ratio"))


@dataclass(frozen=True)
class GetHardblockLutFfCloneOpportunities:
    group_ids: tuple[str, ...]
    families: tuple[str, ...] = ("hardblock_input_driver",)
    max_paths_per_group: int = 8
    max_candidates_per_group: int = 4
    min_fanout: int = 2
    max_fanout: int = 512
    slack_window_ns: float = 0.25
    allow_control_nets: bool = False
    kind: ClassVar[str] = "get_hardblock_lut_ff_clone_opportunities"

    def __post_init__(self) -> None:
        object.__setattr__(self, "group_ids", _group_ids(self.group_ids, field="group_ids"))
        if not self.group_ids:
            raise ValueError("group_ids must not be empty")
        object.__setattr__(self, "families", _non_empty_string_tuple(self.families, field="families"))
        for field in (
            "max_paths_per_group",
            "max_candidates_per_group",
            "min_fanout",
            "max_fanout",
        ):
            object.__setattr__(self, field, _positive_int(getattr(self, field), field=field))
        object.__setattr__(self, "slack_window_ns", _non_negative_float(self.slack_window_ns, field="slack_window_ns"))
        object.__setattr__(self, "allow_control_nets", _bool(self.allow_control_nets, field="allow_control_nets"))


@dataclass(frozen=True)
class PhysoptTarget:
    mode: Literal["global", "most_critical_group", "groups"]
    group_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.mode not in {"global", "most_critical_group", "groups"}:
            raise ValueError(
                "target.mode must be one of: global, most_critical_group, groups"
            )
        group_ids = _group_ids(self.group_ids, field="target.group_ids")
        if self.mode == "groups" and not group_ids:
            raise ValueError("target.group_ids must not be empty for groups mode")
        if self.mode in {"global", "most_critical_group"} and group_ids:
            raise ValueError(
                "target.group_ids must be empty for global and most_critical_group modes"
            )
        object.__setattr__(self, "group_ids", group_ids)


@dataclass(frozen=True)
class BoundaryPhysoptRequest:
    target: PhysoptTarget
    action_id: str = "physopt.design"
    options: tuple[str, ...] = ()
    temporary_setup_wns_target_ns: float | None = None
    rationale: str = ""
    evidence_refs: tuple[str, ...] = ()
    kind: ClassVar[str] = "boundary_physopt_request"

    def __post_init__(self) -> None:
        if not isinstance(self.action_id, str) or not self.action_id.strip():
            raise ValueError("action_id must be a non-empty string")
        if not isinstance(self.target, PhysoptTarget):
            raise ValueError("target must be a PhysoptTarget")
        if not isinstance(self.rationale, str):
            raise ValueError("rationale must be a string")
        object.__setattr__(self, "action_id", self.action_id.strip())
        object.__setattr__(
            self,
            "options",
            _non_empty_string_tuple(self.options, field="options"),
        )
        object.__setattr__(
            self,
            "temporary_setup_wns_target_ns",
            normalize_temporary_setup_wns_target(
                self.temporary_setup_wns_target_ns
            ),
        )
        object.__setattr__(
            self,
            "evidence_refs",
            _non_empty_string_tuple(self.evidence_refs, field="evidence_refs"),
        )


ProposePhysopt = BoundaryPhysoptRequest


@dataclass(frozen=True)
class BoundaryPhysoptDirectiveRequest:
    directive: str
    action_id: str = "physopt.directive"
    temporary_setup_wns_target_ns: float | None = None
    rationale: str = ""
    evidence_refs: tuple[str, ...] = ()
    kind: ClassVar[str] = "boundary_physopt_directive_request"

    def __post_init__(self) -> None:
        if not isinstance(self.action_id, str) or not self.action_id.strip():
            raise ValueError("action_id must be a non-empty string")
        if not isinstance(self.directive, str) or not self.directive.strip():
            raise ValueError("directive must be a non-empty string")
        if not isinstance(self.rationale, str):
            raise ValueError("rationale must be a string")
        object.__setattr__(self, "action_id", self.action_id.strip())
        object.__setattr__(self, "directive", self.directive.strip())
        object.__setattr__(
            self,
            "temporary_setup_wns_target_ns",
            normalize_temporary_setup_wns_target(
                self.temporary_setup_wns_target_ns
            ),
        )
        object.__setattr__(
            self,
            "evidence_refs",
            _non_empty_string_tuple(self.evidence_refs, field="evidence_refs"),
        )


ProposePhysoptDirective = BoundaryPhysoptDirectiveRequest


@dataclass(frozen=True)
class BoundaryRegisteredActionRequest:
    action_id: str
    params: Mapping[str, Any]
    rationale: str = ""
    evidence_refs: tuple[str, ...] = ()
    kind: ClassVar[str] = "boundary_registered_action_request"

    def __post_init__(self) -> None:
        if not isinstance(self.action_id, str) or not self.action_id.strip():
            raise ValueError("action_id must be a non-empty string")
        if not isinstance(self.params, Mapping):
            raise ValueError("params must be a mapping")
        if not isinstance(self.rationale, str):
            raise ValueError("rationale must be a string")
        object.__setattr__(self, "action_id", self.action_id.strip())
        object.__setattr__(self, "params", dict(self.params))
        object.__setattr__(self, "evidence_refs", _non_empty_string_tuple(self.evidence_refs, field="evidence_refs"))


PlannerBoundaryRequest: TypeAlias = (
    GetGlobalFeatures
    | GetRoutePressureFeatures
    | ListPathGroups
    | GetMostCriticalGroupFeatures
    | GetPathGroupFeatures
    | GetOverlapSummaryWithGroupContext
    | GetOverlapFeatures
    | GetRuntimeScope
    | GetLoadSplitOpportunities
    | GetDetourMoveOpportunities
    | GetHardblockLutFfCloneOpportunities
    | BoundaryPhysoptRequest
    | BoundaryPhysoptDirectiveRequest
    | BoundaryRegisteredActionRequest
)


def request_kind(request: object) -> str:
    kind = getattr(type(request), "kind", None)
    if isinstance(kind, str) and kind:
        return kind
    return type(request).__name__


def decode_planner_boundary_request(payload: Mapping[str, Any]) -> PlannerBoundaryRequest:
    if not isinstance(payload, Mapping):
        raise ValueError("planner-boundary request payload must be a mapping")
    kind = payload.get("kind")
    if not isinstance(kind, str) or not kind:
        raise ValueError("planner-boundary request kind must be a non-empty string")

    if kind == GetGlobalFeatures.kind:
        _reject_unknown_fields(payload, {"kind"})
        return GetGlobalFeatures()
    if kind == GetRoutePressureFeatures.kind:
        _reject_unknown_fields(
            payload,
            {
                "kind",
                "group_id",
                "expansion_tiles",
                "window_size_tiles",
                "max_regions",
            },
        )
        return GetRoutePressureFeatures(
            group_id=payload.get("group_id"),
            expansion_tiles=payload.get("expansion_tiles", 3),
            window_size_tiles=payload.get("window_size_tiles"),
            max_regions=payload.get("max_regions"),
        )
    if kind == ListPathGroups.kind:
        _reject_unknown_fields(payload, {"kind"})
        return ListPathGroups()
    if kind == GetMostCriticalGroupFeatures.kind:
        _reject_unknown_fields(payload, {"kind"})
        return GetMostCriticalGroupFeatures()
    if kind == GetPathGroupFeatures.kind:
        _reject_unknown_fields(payload, {"kind", "group_id"})
        return GetPathGroupFeatures(group_id=payload.get("group_id"))
    if kind == GetOverlapSummaryWithGroupContext.kind:
        _reject_unknown_fields(payload, {"kind"})
        return GetOverlapSummaryWithGroupContext()
    if kind == GetOverlapFeatures.kind:
        _reject_unknown_fields(payload, {"kind", "left_group_id", "right_group_id"})
        return GetOverlapFeatures(
            left_group_id=payload.get("left_group_id"),
            right_group_id=payload.get("right_group_id"),
        )
    if kind == GetRuntimeScope.kind:
        _reject_unknown_fields(payload, {"kind", "group_ids"})
        return GetRuntimeScope(group_ids=payload.get("group_ids", ()))
    if kind == GetLoadSplitOpportunities.kind:
        _reject_unknown_fields(
            payload,
            {
                "kind",
                "group_ids",
                "families",
                "max_candidates_per_group",
                "max_paths_per_group",
                "slack_window_ns",
                "high_fanout_min",
                "lut_spread_min_fanout",
                "lut_spread_max_fanout",
                "lut_spread_min_tiles",
                "critical_ff_min_fanout",
                "max_split_factor",
                "lut_max_split_factor",
                "critical_ff_max_split_factor",
                "allow_control_nets",
            },
        )
        return GetLoadSplitOpportunities(
            group_ids=payload.get("group_ids", ()),
            families=payload.get("families", ("high_fanout", "lut_spread", "critical_ff_fanout")),
            max_candidates_per_group=payload.get("max_candidates_per_group", 4),
            max_paths_per_group=payload.get("max_paths_per_group", 500),
            slack_window_ns=payload.get("slack_window_ns", 0.25),
            high_fanout_min=payload.get("high_fanout_min", 100),
            lut_spread_min_fanout=payload.get("lut_spread_min_fanout", 16),
            lut_spread_max_fanout=payload.get("lut_spread_max_fanout", 80),
            lut_spread_min_tiles=payload.get("lut_spread_min_tiles", 24),
            critical_ff_min_fanout=payload.get("critical_ff_min_fanout", 3),
            max_split_factor=payload.get("max_split_factor", 8),
            lut_max_split_factor=payload.get("lut_max_split_factor", 4),
            critical_ff_max_split_factor=payload.get("critical_ff_max_split_factor", 4),
            allow_control_nets=payload.get("allow_control_nets", False),
        )
    if kind == GetDetourMoveOpportunities.kind:
        _reject_unknown_fields(
            payload,
            {
                "kind",
                "group_ids",
                "max_paths_per_group",
                "min_detour_ratio",
                "max_candidates_per_group",
                "max_impacted_nets_per_cell",
                "max_total_impacted_nets",
                "max_net_loads",
            },
        )
        return GetDetourMoveOpportunities(
            group_ids=payload.get("group_ids", ()),
            max_paths_per_group=payload.get("max_paths_per_group", 8),
            min_detour_ratio=payload.get("min_detour_ratio", 1.0),
            max_candidates_per_group=payload.get("max_candidates_per_group", 8),
            max_impacted_nets_per_cell=payload.get("max_impacted_nets_per_cell", 16),
            max_total_impacted_nets=payload.get("max_total_impacted_nets", 128),
            max_net_loads=payload.get("max_net_loads", 128),
        )
    if kind == GetHardblockLutFfCloneOpportunities.kind:
        _reject_unknown_fields(
            payload,
            {
                "kind",
                "group_ids",
                "families",
                "max_paths_per_group",
                "max_candidates_per_group",
                "min_fanout",
                "max_fanout",
                "slack_window_ns",
                "allow_control_nets",
            },
        )
        return GetHardblockLutFfCloneOpportunities(
            group_ids=payload.get("group_ids", ()),
            families=payload.get("families", ("hardblock_input_driver",)),
            max_paths_per_group=payload.get("max_paths_per_group", 8),
            max_candidates_per_group=payload.get("max_candidates_per_group", 4),
            min_fanout=payload.get("min_fanout", 2),
            max_fanout=payload.get("max_fanout", 512),
            slack_window_ns=payload.get("slack_window_ns", 0.25),
            allow_control_nets=payload.get("allow_control_nets", False),
        )
    if kind in {BoundaryPhysoptRequest.kind, "propose_physopt"}:
        _reject_forbidden_action_fields(payload)
        _reject_unknown_fields(
            payload,
            {
                "kind",
                "action_id",
                "options",
                "target",
                "temporary_setup_wns_target_ns",
                "rationale",
                "evidence_refs",
            },
        )
        target = _decode_physopt_target(payload.get("target"))
        return BoundaryPhysoptRequest(
            target=target,
            action_id=payload.get("action_id", "physopt.design"),
            options=payload.get("options", ()),
            temporary_setup_wns_target_ns=payload.get(
                "temporary_setup_wns_target_ns"
            ),
            rationale=payload.get("rationale", ""),
            evidence_refs=payload.get("evidence_refs", ()),
        )
    if kind in {BoundaryPhysoptDirectiveRequest.kind, "propose_physopt_directive"}:
        _reject_forbidden_action_fields(payload)
        _reject_unknown_fields(
            payload,
            {
                "kind",
                "action_id",
                "directive",
                "temporary_setup_wns_target_ns",
                "rationale",
                "evidence_refs",
            },
        )
        return BoundaryPhysoptDirectiveRequest(
            action_id=payload.get("action_id", "physopt.directive"),
            directive=payload.get("directive"),
            temporary_setup_wns_target_ns=payload.get(
                "temporary_setup_wns_target_ns"
            ),
            rationale=payload.get("rationale", ""),
            evidence_refs=payload.get("evidence_refs", ()),
        )
    if kind in {BoundaryRegisteredActionRequest.kind, "choose_action"}:
        _reject_unknown_fields(
            payload,
            {"kind", "action_id", "params", "rationale", "evidence_refs"},
        )
        return BoundaryRegisteredActionRequest(
            action_id=payload.get("action_id"),
            params=payload.get("params", {}),
            rationale=payload.get("rationale", ""),
            evidence_refs=payload.get("evidence_refs", ()),
        )
    raise ValueError(f"unsupported planner-boundary request kind {kind!r}")


def _decode_physopt_target(payload: object) -> PhysoptTarget:
    if not isinstance(payload, Mapping):
        raise ValueError("target must be a mapping")
    _reject_forbidden_action_fields(payload)
    _reject_unknown_fields(payload, {"mode", "group_ids"}, field_prefix="target")
    return PhysoptTarget(
        mode=payload.get("mode"),
        group_ids=payload.get("group_ids", ()),
    )


def _reject_unknown_fields(
    payload: Mapping[str, Any],
    allowed: set[str],
    *,
    field_prefix: str | None = None,
) -> None:
    unknown = sorted(str(key) for key in payload if key not in allowed)
    if unknown:
        prefix = "" if field_prefix is None else f"{field_prefix}."
        raise ValueError(f"unknown field(s): {', '.join(prefix + key for key in unknown)}")


def _reject_forbidden_action_fields(payload: Mapping[str, Any]) -> None:
    forbidden = sorted(str(key) for key in payload if key in _FORBIDDEN_ACTION_REQUEST_FIELDS)
    if forbidden:
        raise ValueError(
            "forbidden boundary action field(s): " + ", ".join(forbidden)
        )


def _group_ids(value: object, *, field: str) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be a sequence of group IDs")
    result: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        group_id = _group_id(item, f"{field}[{index}]")
        if group_id in seen:
            raise ValueError(f"{field} contains duplicate group ID {group_id!r}")
        result.append(group_id)
        seen.add(group_id)
    return tuple(result)


def _group_id(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _non_empty_string_tuple(value: object, *, field: str) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be a sequence of strings")
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{field}[{index}] must be a non-empty string")
        result.append(item.strip())
    return tuple(result)


def _positive_int_pair(value: object, *, field: str) -> tuple[int, int]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be a two-item sequence of positive integers")
    if len(value) != 2:
        raise ValueError(f"{field} must contain exactly two values")
    return (
        _positive_int(value[0], field=f"{field}[0]"),
        _positive_int(value[1], field=f"{field}[1]"),
    )


def _positive_int(value: object, *, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValueError(f"{field} must be a positive integer")
    return value


def _positive_float(value: object, *, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) <= 0:
        raise ValueError(f"{field} must be a positive number")
    return float(value)


def _non_negative_float(value: object, *, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) < 0:
        raise ValueError(f"{field} must be a non-negative number")
    return float(value)


def _bool(value: object, *, field: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be a boolean")
    return value

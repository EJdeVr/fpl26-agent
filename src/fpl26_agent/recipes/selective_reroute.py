from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.recipes.base import RecipeScopeKind, stable_scope_digest
from fpl26_agent.types import ActionId


SELECTIVE_REROUTE_RECIPE_NAME = "selective_reroute"
SELECTIVE_REROUTE_RECIPE_VERSION = "p5-seam3"

REROUTE_HOT_BRANCH = ActionId.REROUTE_HOT_BRANCH.value
REROUTE_SHARED_SUBPATH = ActionId.REROUTE_SHARED_SUBPATH.value
SELECTIVE_REROUTE_ACTION_IDS = {REROUTE_HOT_BRANCH, REROUTE_SHARED_SUBPATH}

SUPPORTED_ROUTE_MODES = {"targeted"}
DEFAULT_ROUTE_DIRECTIVE = "Default"

UNSUPPORTED_REROUTE_ACTION = "unsupported_reroute_action"
UNSUPPORTED_REROUTE_PARAM = "unsupported_reroute_param"
INVALID_ROUTE_MODE = "invalid_route_mode"
INVALID_ROUTE_DIRECTIVE = "invalid_route_directive"
INVALID_REROUTE_LIMIT = "invalid_reroute_limit"
EMPTY_REROUTE_SCOPE = "empty_reroute_scope"
DUPLICATE_REROUTE_SCOPE = "duplicate_reroute_scope"
UNRESOLVED_REROUTE_SCOPE = "unresolved_reroute_scope"
REROUTE_SCOPE_OVER_LIMIT = "reroute_scope_over_limit"
NO_SHARED_REROUTE_SCOPE = "no_shared_reroute_scope"


@dataclass(frozen=True)
class SelectiveRerouteNormalizedParams:
    max_nets: int
    max_pins: int
    route_mode: str
    timeout_sec: int
    max_subpaths: int | None = None
    route_directive: str = DEFAULT_ROUTE_DIRECTIVE

    def to_action_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {
            "max_nets": self.max_nets,
            "max_pins": self.max_pins,
            "route_mode": self.route_mode,
            "route_directive": self.route_directive,
            "timeout_sec": self.timeout_sec,
        }
        if self.max_subpaths is not None:
            params["max_subpaths"] = self.max_subpaths
        return params


@dataclass(frozen=True)
class SelectiveReroutePlan:
    action_id: str
    preset_ref: str | None
    normalized_params: SelectiveRerouteNormalizedParams
    net_names: tuple[str, ...]
    pin_names: tuple[str, ...]
    source_path_indexes: tuple[int, ...]
    reason_tags: tuple[str, ...]
    source_path_branch_indexes: Mapping[int, tuple[int, ...]]

    def __post_init__(self) -> None:
        _validate_scope_names(
            net_names=self.net_names,
            pin_names=self.pin_names,
            max_nets=self.normalized_params.max_nets,
            max_pins=self.normalized_params.max_pins,
        )
        if not self.reason_tags:
            raise ValueError(EMPTY_REROUTE_SCOPE)
        if not self.source_path_indexes:
            raise ValueError(EMPTY_REROUTE_SCOPE)

    def scope_data(self) -> dict[str, Any]:
        return {
            "recipe": SELECTIVE_REROUTE_RECIPE_NAME,
            "recipe_version": SELECTIVE_REROUTE_RECIPE_VERSION,
            "preset_ref": self.preset_ref,
            "route_mode": self.normalized_params.route_mode,
            "route_directive": self.normalized_params.route_directive,
            "timeout_sec": self.normalized_params.timeout_sec,
            "max_nets": self.normalized_params.max_nets,
            "max_pins": self.normalized_params.max_pins,
            "max_subpaths": self.normalized_params.max_subpaths,
            "net_names": list(self.net_names),
            "pin_names": list(self.pin_names),
            "source_path_indexes": list(self.source_path_indexes),
            "branch_indexes": {
                str(path_index): list(branch_indexes)
                for path_index, branch_indexes in sorted(
                    self.source_path_branch_indexes.items()
                )
            },
            "reason_tags": list(self.reason_tags),
            "route_steps": ["unroute_selected_scope", "route_selected_scope"],
        }

    def scope_digest(self) -> str:
        return stable_scope_digest(
            scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
            scope_data=self.scope_data(),
        )


def plan_selective_reroute_scope(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    preset_ref: str | None,
    critical_paths: Iterable[ContestCriticalPath],
) -> SelectiveReroutePlan:
    normalized = normalize_selective_reroute_params(
        action_id=action_id,
        params=params,
        estimated_runtime_sec=estimated_runtime_sec,
    )
    paths = tuple(_sort_paths(critical_paths))
    if not paths:
        raise ValueError(EMPTY_REROUTE_SCOPE)
    if action_id == REROUTE_HOT_BRANCH:
        return _plan_hot_branch(
            normalized=normalized,
            preset_ref=preset_ref,
            paths=paths,
        )
    if action_id == REROUTE_SHARED_SUBPATH:
        return _plan_shared_subpath(
            normalized=normalized,
            preset_ref=preset_ref,
            paths=paths,
        )
    raise ValueError(UNSUPPORTED_REROUTE_ACTION)


def normalize_selective_reroute_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
) -> SelectiveRerouteNormalizedParams:
    if action_id not in SELECTIVE_REROUTE_ACTION_IDS:
        raise ValueError(UNSUPPORTED_REROUTE_ACTION)
    allowed = {"max_nets", "max_pins", "route_mode", "route_directive"}
    if action_id == REROUTE_SHARED_SUBPATH:
        allowed.add("max_subpaths")
    unexpected = set(params) - allowed
    if unexpected:
        raise ValueError(UNSUPPORTED_REROUTE_PARAM)
    max_nets = _positive_int(params.get("max_nets"), INVALID_REROUTE_LIMIT)
    max_pins = _positive_int(params.get("max_pins", max_nets), INVALID_REROUTE_LIMIT)
    route_mode = params.get("route_mode")
    if route_mode not in SUPPORTED_ROUTE_MODES:
        raise ValueError(INVALID_ROUTE_MODE)
    route_directive = params.get("route_directive", DEFAULT_ROUTE_DIRECTIVE)
    if route_directive != DEFAULT_ROUTE_DIRECTIVE:
        raise ValueError(INVALID_ROUTE_DIRECTIVE)
    timeout_sec = _positive_int(estimated_runtime_sec, INVALID_REROUTE_LIMIT)
    max_subpaths: int | None = None
    if action_id == REROUTE_SHARED_SUBPATH:
        max_subpaths = _positive_int(params.get("max_subpaths"), INVALID_REROUTE_LIMIT)
    return SelectiveRerouteNormalizedParams(
        max_nets=max_nets,
        max_pins=max_pins,
        max_subpaths=max_subpaths,
        route_mode=str(route_mode),
        route_directive=str(route_directive),
        timeout_sec=timeout_sec,
    )


def selective_reroute_scope_digest(plan: SelectiveReroutePlan) -> str:
    return plan.scope_digest()


def is_selective_reroute_action(action_id: str) -> bool:
    return action_id in SELECTIVE_REROUTE_ACTION_IDS


def _plan_hot_branch(
    *,
    normalized: SelectiveRerouteNormalizedParams,
    preset_ref: str | None,
    paths: tuple[ContestCriticalPath, ...],
) -> SelectiveReroutePlan:
    selected_nets: list[str] = []
    source_path_indexes: list[int] = []
    branch_indexes: dict[int, list[int]] = defaultdict(list)
    for path in paths:
        for branch_index, net_name in enumerate(path.nets):
            if not _is_resolved_name(net_name):
                raise ValueError(UNRESOLVED_REROUTE_SCOPE)
            if net_name in selected_nets:
                continue
            selected_nets.append(net_name)
            if path.path_index not in source_path_indexes:
                source_path_indexes.append(path.path_index)
            branch_indexes[path.path_index].append(branch_index)
            if len(selected_nets) >= normalized.max_nets:
                return SelectiveReroutePlan(
                    action_id=REROUTE_HOT_BRANCH,
                    preset_ref=preset_ref,
                    normalized_params=normalized,
                    net_names=tuple(selected_nets),
                    pin_names=(),
                    source_path_indexes=tuple(source_path_indexes),
                    source_path_branch_indexes=_freeze_branch_indexes(branch_indexes),
                    reason_tags=("worst_contest_path_branch", "targeted_net_scope"),
                )
    if not selected_nets:
        raise ValueError(EMPTY_REROUTE_SCOPE)
    return SelectiveReroutePlan(
        action_id=REROUTE_HOT_BRANCH,
        preset_ref=preset_ref,
        normalized_params=normalized,
        net_names=tuple(selected_nets),
        pin_names=(),
        source_path_indexes=tuple(source_path_indexes),
        source_path_branch_indexes=_freeze_branch_indexes(branch_indexes),
        reason_tags=("worst_contest_path_branch", "targeted_net_scope"),
    )


def _plan_shared_subpath(
    *,
    normalized: SelectiveRerouteNormalizedParams,
    preset_ref: str | None,
    paths: tuple[ContestCriticalPath, ...],
) -> SelectiveReroutePlan:
    if normalized.max_subpaths is None:
        raise ValueError(INVALID_REROUTE_LIMIT)
    selected_paths = paths[: normalized.max_subpaths]
    path_indexes_by_net: dict[str, set[int]] = defaultdict(set)
    branch_indexes_by_net: dict[str, dict[int, list[int]]] = defaultdict(
        lambda: defaultdict(list)
    )
    first_seen: dict[str, tuple[int, int, int]] = {}
    for path_order, path in enumerate(selected_paths):
        for branch_index, net_name in enumerate(path.nets):
            if not _is_resolved_name(net_name):
                raise ValueError(UNRESOLVED_REROUTE_SCOPE)
            path_indexes_by_net[net_name].add(path.path_index)
            branch_indexes_by_net[net_name][path.path_index].append(branch_index)
            first_seen.setdefault(net_name, (path_order, branch_index, path.path_index))
    repeated = [
        net_name
        for net_name, path_indexes in path_indexes_by_net.items()
        if len(path_indexes) >= 2
    ]
    if not repeated:
        raise ValueError(NO_SHARED_REROUTE_SCOPE)
    repeated.sort(
        key=lambda net_name: (
            -len(path_indexes_by_net[net_name]),
            first_seen[net_name],
            net_name,
        )
    )
    selected_nets = tuple(repeated[: normalized.max_nets])
    source_path_indexes = tuple(
        sorted({path_index for net in selected_nets for path_index in path_indexes_by_net[net]})
    )
    merged_branch_indexes: dict[int, list[int]] = defaultdict(list)
    for net_name in selected_nets:
        for path_index, indexes in branch_indexes_by_net[net_name].items():
            merged_branch_indexes[path_index].extend(indexes)
    return SelectiveReroutePlan(
        action_id=REROUTE_SHARED_SUBPATH,
        preset_ref=preset_ref,
        normalized_params=normalized,
        net_names=selected_nets,
        pin_names=(),
        source_path_indexes=source_path_indexes,
        source_path_branch_indexes=_freeze_branch_indexes(merged_branch_indexes),
        reason_tags=("shared_contest_path_subpath", "targeted_net_scope"),
    )


def _validate_scope_names(
    *,
    net_names: tuple[str, ...],
    pin_names: tuple[str, ...],
    max_nets: int,
    max_pins: int,
) -> None:
    if not net_names and not pin_names:
        raise ValueError(EMPTY_REROUTE_SCOPE)
    for names in (net_names, pin_names):
        if len(set(names)) != len(names):
            raise ValueError(DUPLICATE_REROUTE_SCOPE)
        if any(not _is_resolved_name(name) for name in names):
            raise ValueError(UNRESOLVED_REROUTE_SCOPE)
    if len(net_names) > max_nets:
        raise ValueError(REROUTE_SCOPE_OVER_LIMIT)
    if len(pin_names) > max_pins:
        raise ValueError(REROUTE_SCOPE_OVER_LIMIT)


def _sort_paths(paths: Iterable[ContestCriticalPath]) -> tuple[ContestCriticalPath, ...]:
    return tuple(sorted(paths, key=lambda path: (path.slack_ns, path.path_index)))


def _positive_int(value: Any, reason_code: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(reason_code)
    return value


def _is_resolved_name(name: str) -> bool:
    return isinstance(name, str) and name.strip() not in {"", "-"}


def _freeze_branch_indexes(
    branch_indexes: Mapping[int, Iterable[int]],
) -> dict[int, tuple[int, ...]]:
    frozen: dict[int, tuple[int, ...]] = {}
    for path_index, indexes in branch_indexes.items():
        frozen[path_index] = tuple(sorted(set(indexes)))
    return frozen

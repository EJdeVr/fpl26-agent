from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.recipes.base import (
    P5_PHYSICAL_ONLY_EQUIVALENCE,
    RecipeExecutionRequest,
    RecipeExecutionResult,
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
    stable_scope_digest,
)
from fpl26_agent.types import ActionId, EquivalenceMode


SELECTIVE_REROUTE_RECIPE_NAME = "selective_reroute"
SELECTIVE_REROUTE_RECIPE_VERSION = "p5-hardening"

REROUTE_HOT_BRANCH = ActionId.REROUTE_HOT_BRANCH.value
REROUTE_SHARED_SUBPATH = ActionId.REROUTE_SHARED_SUBPATH.value
SELECTIVE_REROUTE_ACTION_IDS = {REROUTE_HOT_BRANCH, REROUTE_SHARED_SUBPATH}

ROUTE_MODE_PIN_AUTO_DELAY = "pin_auto_delay"
ROUTE_MODE_NET_DELAY_INDIVIDUAL = "net_delay_individual"
ROUTE_MODE_PRESERVE_RUNTIME_REPAIR = "preserve_runtime_repair"
SUPPORTED_ROUTE_MODES = {
    ROUTE_MODE_PIN_AUTO_DELAY,
    ROUTE_MODE_NET_DELAY_INDIVIDUAL,
    ROUTE_MODE_PRESERVE_RUNTIME_REPAIR,
}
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
NO_SHARED_PHYSICAL_REROUTE_SCOPE = "no_shared_physical_reroute_scope"
MULTISINK_NET_REQUIRES_PIN_SCOPE = "multisink_net_requires_pin_scope"
P6_REPLICATION_CANDIDATE = "p6_replication_candidate"
SITE_LOCAL_REROUTE_SCOPE = "site_local_reroute_scope"
CLOCK_OR_STATIC_REROUTE_SCOPE = "clock_or_static_reroute_scope"
HOLD_RISK_REROUTE_SCOPE = "hold_risk_reroute_scope"
REROUTE_TOOL_FAILED = "reroute_tool_failed"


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
class RerouteBranchEvidence:
    path_index: int
    branch_index: int
    net_name: str
    source_pin: str
    sink_pin: str
    path_slack_ns: float
    path_datapath_delay_ns: float
    path_net_delay_ns: float
    path_logic_delay_ns: float
    path_group: str

    @property
    def route_signature(self) -> str:
        return "|".join((self.net_name, self.source_pin, self.sink_pin))

    def to_scope_data(self) -> dict[str, Any]:
        return {
            "path_index": self.path_index,
            "branch_index": self.branch_index,
            "net_name": self.net_name,
            "source_pin": self.source_pin,
            "sink_pin": self.sink_pin,
            "path_slack_ns": self.path_slack_ns,
            "path_datapath_delay_ns": self.path_datapath_delay_ns,
            "path_net_delay_ns": self.path_net_delay_ns,
            "path_logic_delay_ns": self.path_logic_delay_ns,
            "path_group": self.path_group,
            "route_signature": self.route_signature,
        }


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
    branch_evidence: tuple[RerouteBranchEvidence, ...] = ()
    source_checkpoint_identity: Mapping[str, Any] | None = None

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
        if not self.branch_evidence:
            raise ValueError(EMPTY_REROUTE_SCOPE)

    def scope_data(self) -> dict[str, Any]:
        return {
            "recipe": SELECTIVE_REROUTE_RECIPE_NAME,
            "recipe_version": SELECTIVE_REROUTE_RECIPE_VERSION,
            "action_id": self.action_id,
            "preset_ref": self.preset_ref,
            "route_mode": self.normalized_params.route_mode,
            "route_directive": self.normalized_params.route_directive,
            "route_options": _route_options_for_mode(self.normalized_params.route_mode),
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
            "branch_evidence": [
                evidence.to_scope_data() for evidence in self.branch_evidence
            ],
            "route_signatures": [
                evidence.route_signature for evidence in self.branch_evidence
            ],
            "source_checkpoint_identity": self.source_checkpoint_identity,
            "reason_tags": list(self.reason_tags),
            "route_steps": _route_steps_for_mode(self.normalized_params.route_mode),
        }

    def scope_digest(self) -> str:
        return stable_scope_digest(
            scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
            scope_data=self.scope_data(),
        )


class SelectiveRerouteRecipe:
    name = SELECTIVE_REROUTE_RECIPE_NAME
    version = SELECTIVE_REROUTE_RECIPE_VERSION
    equivalence_mode = P5_PHYSICAL_ONLY_EQUIVALENCE

    def execute(self, request: RecipeExecutionRequest) -> RecipeExecutionResult:
        try:
            plan = plan_selective_reroute_scope(
                action_id=request.action_id,
                params=request.action_params,
                estimated_runtime_sec=request.catalog_entry.estimated_runtime_sec,
                preset_ref=request.catalog_entry.preset_ref,
                critical_paths=tuple(
                    path
                    for path in request.critical_paths
                    if isinstance(path, ContestCriticalPath)
                ),
                snapshot=request.snapshot,
                policy_thresholds=request.policy_thresholds,
                source_checkpoint_identity=request.source_checkpoint_identity,
            )
        except ValueError as exc:
            action_params = selective_reroute_attempt_action_params(
                action_id=request.action_id,
                params=request.action_params,
                estimated_runtime_sec=request.catalog_entry.estimated_runtime_sec,
            )
            return _failed_result(
                request=request,
                action_params=action_params,
                failure_reason_code=str(exc),
                plan=None,
            )

        action_params = plan.normalized_params.to_action_params()
        try:
            if request.open_checkpoint_before_execution:
                request.vivado_session.open_checkpoint(request.scratch_checkpoint_path)
            request.vivado_session.run_route_preset(
                preset_name=request.action_id,
                route_mode=plan.normalized_params.route_mode,
                net_names=plan.net_names,
                pin_names=plan.pin_names,
                route_directive=plan.normalized_params.route_directive,
                timeout_sec=plan.normalized_params.timeout_sec,
            )
            request.vivado_session.save_checkpoint(request.scratch_checkpoint_path)
        except Exception:
            return _failed_result(
                request=request,
                action_params=action_params,
                failure_reason_code=REROUTE_TOOL_FAILED,
                plan=plan,
            )

        provenance = _provenance(
            request=request,
            action_params=action_params,
            mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
            plan=plan,
        )
        return RecipeExecutionResult.mutated_scratch(
            scratch_checkpoint_path=request.scratch_checkpoint_path,
            action_params=action_params,
            provenance=provenance,
        )


def plan_selective_reroute_scope(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    preset_ref: str | None,
    critical_paths: Iterable[ContestCriticalPath],
    snapshot: object | None = None,
    policy_thresholds: object | None = None,
    source_checkpoint_identity: object | None = None,
) -> SelectiveReroutePlan:
    normalized = normalize_selective_reroute_params(
        action_id=action_id,
        params=params,
        estimated_runtime_sec=estimated_runtime_sec,
    )
    _reject_hold_risk_if_needed(
        snapshot=snapshot,
        policy_thresholds=policy_thresholds,
    )
    paths = tuple(_sort_paths(critical_paths))
    if not paths:
        raise ValueError(EMPTY_REROUTE_SCOPE)
    checkpoint_identity = _checkpoint_identity_to_dict(source_checkpoint_identity)
    if action_id == REROUTE_HOT_BRANCH:
        return _plan_hot_branch(
            normalized=normalized,
            preset_ref=preset_ref,
            paths=paths,
            source_checkpoint_identity=checkpoint_identity,
        )
    if action_id == REROUTE_SHARED_SUBPATH:
        return _plan_shared_subpath(
            normalized=normalized,
            preset_ref=preset_ref,
            paths=paths,
            snapshot=snapshot,
            policy_thresholds=policy_thresholds,
            source_checkpoint_identity=checkpoint_identity,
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


def selective_reroute_attempt_scope_digest(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    preset_ref: str | None,
    critical_paths: Iterable[ContestCriticalPath],
    snapshot: object | None = None,
    policy_thresholds: object | None = None,
    source_checkpoint_identity: object | None = None,
) -> str:
    try:
        return plan_selective_reroute_scope(
            action_id=action_id,
            params=params,
            estimated_runtime_sec=estimated_runtime_sec,
            preset_ref=preset_ref,
            critical_paths=critical_paths,
            snapshot=snapshot,
            policy_thresholds=policy_thresholds,
            source_checkpoint_identity=source_checkpoint_identity,
        ).scope_digest()
    except ValueError as exc:
        return stable_scope_digest(
            scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
            scope_data=_failed_scope_data(
                action_id=action_id,
                params=params,
                estimated_runtime_sec=estimated_runtime_sec,
                preset_ref=preset_ref,
                failure_reason_code=str(exc),
                source_checkpoint_identity=_checkpoint_identity_to_dict(
                    source_checkpoint_identity
                ),
            ),
        )


def selective_reroute_attempt_action_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
) -> dict[str, Any]:
    try:
        return normalize_selective_reroute_params(
            action_id=action_id,
            params=params,
            estimated_runtime_sec=estimated_runtime_sec,
        ).to_action_params()
    except ValueError:
        return dict(params)


def is_selective_reroute_action(action_id: str) -> bool:
    return action_id in SELECTIVE_REROUTE_ACTION_IDS


def _failed_result(
    *,
    request: RecipeExecutionRequest,
    action_params: Mapping[str, Any],
    failure_reason_code: str,
    plan: SelectiveReroutePlan | None,
) -> RecipeExecutionResult:
    provenance = _provenance(
        request=request,
        action_params=action_params,
        mutation_status=RecipeMutationStatus.FAILED,
        failure_reason_code=failure_reason_code,
        plan=plan,
    )
    return RecipeExecutionResult.failed(
        scratch_checkpoint_path=request.scratch_checkpoint_path,
        action_params=action_params,
        provenance=provenance,
        failure_reason_code=failure_reason_code,
    )


def _provenance(
    *,
    request: RecipeExecutionRequest,
    action_params: Mapping[str, Any],
    mutation_status: RecipeMutationStatus,
    plan: SelectiveReroutePlan | None,
    failure_reason_code: str | None = None,
) -> RecipeProvenance:
    if plan is None:
        scope_data = _failed_scope_data(
            action_id=request.action_id,
            params=request.action_params,
            estimated_runtime_sec=request.catalog_entry.estimated_runtime_sec,
            preset_ref=request.catalog_entry.preset_ref,
            failure_reason_code=failure_reason_code,
            source_checkpoint_identity=_checkpoint_identity_to_dict(
                request.source_checkpoint_identity
            ),
        )
        scope_digest = stable_scope_digest(
            scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
            scope_data=scope_data,
        )
    else:
        scope_data = plan.scope_data()
        scope_digest = plan.scope_digest()
    return RecipeProvenance(
        candidate_id=request.candidate_id,
        iteration=request.iteration,
        action_id=request.action_id,
        preset_ref=request.catalog_entry.preset_ref,
        action_params=dict(action_params),
        scratch_checkpoint_path=Path(request.scratch_checkpoint_path),
        mutation_status=mutation_status,
        recipe_name=SELECTIVE_REROUTE_RECIPE_NAME,
        recipe_version=SELECTIVE_REROUTE_RECIPE_VERSION,
        scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
        scope_data=scope_data,
        scope_digest=scope_digest,
        failure_reason_code=failure_reason_code,
        equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
    )


def _failed_scope_data(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    preset_ref: str | None,
    failure_reason_code: str | None,
    source_checkpoint_identity: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    action_params = selective_reroute_attempt_action_params(
        action_id=action_id,
        params=params,
        estimated_runtime_sec=estimated_runtime_sec,
    )
    route_mode = action_params.get("route_mode")
    return {
        "recipe": SELECTIVE_REROUTE_RECIPE_NAME,
        "recipe_version": SELECTIVE_REROUTE_RECIPE_VERSION,
        "action_id": action_id,
        "preset_ref": preset_ref,
        "route_mode": route_mode,
        "route_directive": action_params.get("route_directive", DEFAULT_ROUTE_DIRECTIVE),
        "route_options": (
            _route_options_for_mode(route_mode) if route_mode in SUPPORTED_ROUTE_MODES else []
        ),
        "timeout_sec": action_params.get("timeout_sec", estimated_runtime_sec),
        "max_nets": action_params.get("max_nets"),
        "max_pins": action_params.get("max_pins"),
        "max_subpaths": action_params.get("max_subpaths"),
        "net_names": [],
        "pin_names": [],
        "source_path_indexes": [],
        "branch_indexes": {},
        "branch_evidence": [],
        "route_signatures": [],
        "source_checkpoint_identity": source_checkpoint_identity,
        "reason_tags": [failure_reason_code or "reroute_planning_failed"],
        "route_steps": [],
        "later_phase_candidate": (
            "p6_clustered_replication"
            if failure_reason_code == P6_REPLICATION_CANDIDATE
            else None
        ),
    }


def _plan_hot_branch(
    *,
    normalized: SelectiveRerouteNormalizedParams,
    preset_ref: str | None,
    paths: tuple[ContestCriticalPath, ...],
    source_checkpoint_identity: Mapping[str, Any] | None,
) -> SelectiveReroutePlan:
    candidates = _safe_branch_candidates(paths)
    if not candidates:
        raise ValueError(EMPTY_REROUTE_SCOPE)
    if normalized.route_mode == ROUTE_MODE_NET_DELAY_INDIVIDUAL:
        selected = _select_low_fanout_net_branches(
            candidates,
            max_nets=normalized.max_nets,
        )
        if not selected:
            raise ValueError(MULTISINK_NET_REQUIRES_PIN_SCOPE)
        return _make_plan(
            action_id=REROUTE_HOT_BRANCH,
            preset_ref=preset_ref,
            normalized=normalized,
            selected=selected,
            net_names=tuple(_unique_in_order(evidence.net_name for evidence in selected)),
            pin_names=(),
            source_checkpoint_identity=source_checkpoint_identity,
            reason_tags=("worst_contest_path_branch", "net_delay_individual"),
        )
    selected = _select_pin_branches(candidates, max_pins=normalized.max_pins)
    if not selected:
        raise ValueError(EMPTY_REROUTE_SCOPE)
    return _make_plan(
        action_id=REROUTE_HOT_BRANCH,
        preset_ref=preset_ref,
        normalized=normalized,
        selected=selected,
        net_names=(),
        pin_names=tuple(_unique_in_order(evidence.sink_pin for evidence in selected)),
        source_checkpoint_identity=source_checkpoint_identity,
        reason_tags=("worst_contest_path_branch", "branch_pin_scope"),
    )


def _plan_shared_subpath(
    *,
    normalized: SelectiveRerouteNormalizedParams,
    preset_ref: str | None,
    paths: tuple[ContestCriticalPath, ...],
    snapshot: object | None,
    policy_thresholds: object | None,
    source_checkpoint_identity: Mapping[str, Any] | None,
) -> SelectiveReroutePlan:
    if normalized.max_subpaths is None:
        raise ValueError(INVALID_REROUTE_LIMIT)
    selected_paths = paths[: normalized.max_subpaths]
    candidates = _safe_branch_candidates(selected_paths)
    repeated_sink_branches = _repeated_sink_pin_branches(candidates)
    if not repeated_sink_branches:
        if _has_repeated_net_with_distinct_sinks(candidates):
            if _looks_like_p6_replication_candidate(
                snapshot=snapshot,
                policy_thresholds=policy_thresholds,
            ):
                raise ValueError(P6_REPLICATION_CANDIDATE)
            raise ValueError(NO_SHARED_PHYSICAL_REROUTE_SCOPE)
        raise ValueError(NO_SHARED_REROUTE_SCOPE)
    if normalized.route_mode == ROUTE_MODE_NET_DELAY_INDIVIDUAL:
        selected = _select_repeated_low_fanout_net_groups(
            repeated_sink_branches,
            max_nets=normalized.max_nets,
        )
        if not selected:
            raise ValueError(MULTISINK_NET_REQUIRES_PIN_SCOPE)
        return _make_plan(
            action_id=REROUTE_SHARED_SUBPATH,
            preset_ref=preset_ref,
            normalized=normalized,
            selected=selected,
            net_names=tuple(_unique_in_order(evidence.net_name for evidence in selected)),
            pin_names=(),
            source_checkpoint_identity=source_checkpoint_identity,
            reason_tags=("shared_physical_branch", "net_delay_individual"),
        )
    selected = _select_repeated_pin_groups(
        repeated_sink_branches,
        max_pins=normalized.max_pins,
    )
    return _make_plan(
        action_id=REROUTE_SHARED_SUBPATH,
        preset_ref=preset_ref,
        normalized=normalized,
        selected=selected,
        net_names=(),
        pin_names=tuple(_unique_in_order(evidence.sink_pin for evidence in selected)),
        source_checkpoint_identity=source_checkpoint_identity,
        reason_tags=("shared_physical_branch", "branch_pin_scope"),
    )


def _make_plan(
    *,
    action_id: str,
    preset_ref: str | None,
    normalized: SelectiveRerouteNormalizedParams,
    selected: tuple[RerouteBranchEvidence, ...],
    net_names: tuple[str, ...],
    pin_names: tuple[str, ...],
    source_checkpoint_identity: Mapping[str, Any] | None,
    reason_tags: tuple[str, ...],
) -> SelectiveReroutePlan:
    branch_indexes: dict[int, list[int]] = defaultdict(list)
    for evidence in selected:
        branch_indexes[evidence.path_index].append(evidence.branch_index)
    source_path_indexes = tuple(_unique_in_order(e.path_index for e in selected))
    return SelectiveReroutePlan(
        action_id=action_id,
        preset_ref=preset_ref,
        normalized_params=normalized,
        net_names=net_names,
        pin_names=pin_names,
        source_path_indexes=source_path_indexes,
        source_path_branch_indexes=_freeze_branch_indexes(branch_indexes),
        branch_evidence=selected,
        source_checkpoint_identity=source_checkpoint_identity,
        reason_tags=reason_tags,
    )


def _safe_branch_candidates(
    paths: Iterable[ContestCriticalPath],
) -> tuple[RerouteBranchEvidence, ...]:
    skipped_site_local = False
    skipped_static = False
    candidates: list[RerouteBranchEvidence] = []
    for path in paths:
        if len(path.nets) != len(path.net_source_pins) or len(path.nets) != len(
            path.net_sink_pins
        ):
            raise ValueError(UNRESOLVED_REROUTE_SCOPE)
        for branch_index, net_name in enumerate(path.nets):
            source_pin = path.net_source_pins[branch_index]
            sink_pin = path.net_sink_pins[branch_index]
            if not (
                _is_resolved_name(net_name)
                and _is_resolved_name(source_pin)
                and _is_resolved_name(sink_pin)
            ):
                raise ValueError(UNRESOLVED_REROUTE_SCOPE)
            if _is_static_like_net_name(net_name):
                skipped_static = True
                continue
            if _is_site_local_branch(source_pin, sink_pin):
                skipped_site_local = True
                continue
            candidates.append(
                RerouteBranchEvidence(
                    path_index=path.path_index,
                    branch_index=branch_index,
                    net_name=net_name,
                    source_pin=source_pin,
                    sink_pin=sink_pin,
                    path_slack_ns=path.slack_ns,
                    path_datapath_delay_ns=path.datapath_delay_ns,
                    path_net_delay_ns=path.net_delay_ns,
                    path_logic_delay_ns=path.logic_delay_ns,
                    path_group=path.group,
                )
            )
    if not candidates:
        if skipped_static:
            raise ValueError(CLOCK_OR_STATIC_REROUTE_SCOPE)
        if skipped_site_local:
            raise ValueError(SITE_LOCAL_REROUTE_SCOPE)
    return tuple(candidates)


def _select_pin_branches(
    candidates: Iterable[RerouteBranchEvidence],
    *,
    max_pins: int,
) -> tuple[RerouteBranchEvidence, ...]:
    selected: list[RerouteBranchEvidence] = []
    seen_pins: set[str] = set()
    for evidence in candidates:
        if evidence.sink_pin in seen_pins:
            continue
        selected.append(evidence)
        seen_pins.add(evidence.sink_pin)
        if len(selected) >= max_pins:
            break
    return tuple(selected)


def _select_low_fanout_net_branches(
    candidates: Iterable[RerouteBranchEvidence],
    *,
    max_nets: int,
) -> tuple[RerouteBranchEvidence, ...]:
    candidate_tuple = tuple(candidates)
    sink_pins_by_net: dict[str, set[str]] = defaultdict(set)
    for evidence in candidate_tuple:
        sink_pins_by_net[evidence.net_name].add(evidence.sink_pin)
    selected: list[RerouteBranchEvidence] = []
    seen_nets: set[str] = set()
    for evidence in candidate_tuple:
        if evidence.net_name in seen_nets:
            continue
        if len(sink_pins_by_net[evidence.net_name]) > 1:
            continue
        selected.append(evidence)
        seen_nets.add(evidence.net_name)
        if len(selected) >= max_nets:
            break
    return tuple(selected)


def _select_repeated_pin_groups(
    candidates: Iterable[RerouteBranchEvidence],
    *,
    max_pins: int,
) -> tuple[RerouteBranchEvidence, ...]:
    selected_pins: set[str] = set()
    selected: list[RerouteBranchEvidence] = []
    for evidence in candidates:
        if evidence.sink_pin not in selected_pins:
            if len(selected_pins) >= max_pins:
                continue
            selected_pins.add(evidence.sink_pin)
        if evidence.sink_pin in selected_pins:
            selected.append(evidence)
    return tuple(selected)


def _select_repeated_low_fanout_net_groups(
    candidates: Iterable[RerouteBranchEvidence],
    *,
    max_nets: int,
) -> tuple[RerouteBranchEvidence, ...]:
    candidate_tuple = tuple(candidates)
    sink_pins_by_net: dict[str, set[str]] = defaultdict(set)
    for evidence in candidate_tuple:
        sink_pins_by_net[evidence.net_name].add(evidence.sink_pin)
    selected_nets: set[str] = set()
    selected: list[RerouteBranchEvidence] = []
    for evidence in candidate_tuple:
        if len(sink_pins_by_net[evidence.net_name]) > 1:
            continue
        if evidence.net_name not in selected_nets:
            if len(selected_nets) >= max_nets:
                continue
            selected_nets.add(evidence.net_name)
        if evidence.net_name in selected_nets:
            selected.append(evidence)
    return tuple(selected)


def _repeated_sink_pin_branches(
    candidates: Iterable[RerouteBranchEvidence],
) -> tuple[RerouteBranchEvidence, ...]:
    by_signature: dict[tuple[str, str], list[RerouteBranchEvidence]] = defaultdict(list)
    for evidence in candidates:
        by_signature[(evidence.net_name, evidence.sink_pin)].append(evidence)
    selected: list[RerouteBranchEvidence] = []
    for branch_group in by_signature.values():
        path_indexes = {evidence.path_index for evidence in branch_group}
        if len(path_indexes) >= 2:
            selected.extend(branch_group)
    return tuple(
        sorted(selected, key=lambda item: (item.path_slack_ns, item.path_index, item.branch_index))
    )


def _has_repeated_net_with_distinct_sinks(
    candidates: Iterable[RerouteBranchEvidence],
) -> bool:
    path_indexes_by_net: dict[str, set[int]] = defaultdict(set)
    sink_pins_by_net: dict[str, set[str]] = defaultdict(set)
    for evidence in candidates:
        path_indexes_by_net[evidence.net_name].add(evidence.path_index)
        sink_pins_by_net[evidence.net_name].add(evidence.sink_pin)
    return any(
        len(path_indexes_by_net[net_name]) >= 2 and len(sink_pins_by_net[net_name]) >= 2
        for net_name in path_indexes_by_net
    )


def _looks_like_p6_replication_candidate(
    *,
    snapshot: object | None,
    policy_thresholds: object | None,
) -> bool:
    if snapshot is None or policy_thresholds is None:
        return False
    fanout_cluster_score = getattr(snapshot, "fanout_cluster_score_max", 0.0)
    fanout_threshold = getattr(policy_thresholds, "fanout_cluster_score_min", None)
    if fanout_threshold is None:
        return False
    return fanout_cluster_score >= fanout_threshold


def _reject_hold_risk_if_needed(
    *,
    snapshot: object | None,
    policy_thresholds: object | None,
) -> None:
    if snapshot is None or policy_thresholds is None:
        return
    strong_hold_margin = getattr(policy_thresholds, "strong_hold_margin_ns_min", None)
    if strong_hold_margin is None:
        return
    hold_margin = getattr(snapshot, "hold_margin_min_ns", None)
    if hold_margin is None or hold_margin < strong_hold_margin:
        raise ValueError(HOLD_RISK_REROUTE_SCOPE)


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


def _is_static_like_net_name(net_name: str) -> bool:
    normalized = net_name.strip().lower()
    return normalized in {
        "<const0>",
        "<const1>",
        "const0",
        "const1",
        "global_logic0",
        "global_logic1",
        "gnd",
        "vcc",
    }


def _is_site_local_branch(source_pin: str, sink_pin: str) -> bool:
    return _leaf_cell_name(source_pin) == _leaf_cell_name(sink_pin)


def _leaf_cell_name(pin_name: str) -> str:
    if "/" not in pin_name:
        return pin_name
    return pin_name.rsplit("/", 1)[0]


def _freeze_branch_indexes(
    branch_indexes: Mapping[int, Iterable[int]],
) -> dict[int, tuple[int, ...]]:
    frozen: dict[int, tuple[int, ...]] = {}
    for path_index, indexes in branch_indexes.items():
        frozen[path_index] = tuple(sorted(set(indexes)))
    return frozen


def _unique_in_order(values: Iterable[Any]) -> tuple[Any, ...]:
    seen: set[Any] = set()
    unique: list[Any] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        unique.append(value)
    return tuple(unique)


def _route_options_for_mode(route_mode: object) -> list[str]:
    if route_mode == ROUTE_MODE_PIN_AUTO_DELAY:
        return ["-pins", "-auto_delay"]
    if route_mode == ROUTE_MODE_NET_DELAY_INDIVIDUAL:
        return ["-nets", "-delay", "individual"]
    if route_mode == ROUTE_MODE_PRESERVE_RUNTIME_REPAIR:
        return ["-preserve", "-directive", "RuntimeOptimized"]
    return []


def _route_steps_for_mode(route_mode: str) -> list[str]:
    if route_mode == ROUTE_MODE_PIN_AUTO_DELAY:
        return ["unroute_selected_pins", "route_selected_pins_auto_delay"]
    if route_mode == ROUTE_MODE_NET_DELAY_INDIVIDUAL:
        return ["unroute_each_net", "route_each_net_delay"]
    if route_mode == ROUTE_MODE_PRESERVE_RUNTIME_REPAIR:
        return ["check_partial_route_status", "preserve_runtime_repair"]
    return []


def _checkpoint_identity_to_dict(identity: object | None) -> Mapping[str, Any] | None:
    if identity is None:
        return None
    if hasattr(identity, "to_dict"):
        data = identity.to_dict()
    elif isinstance(identity, Mapping):
        data = identity
    else:
        return {"repr": repr(identity)}
    return {str(key): value for key, value in dict(data).items()}

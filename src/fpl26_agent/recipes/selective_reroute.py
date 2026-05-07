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
from fpl26_agent.sessions.rw_worker_client import (
    RwWorkerClientError,
    validate_selective_reroute_response,
)
from fpl26_agent.types import ActionId, EquivalenceMode


SELECTIVE_REROUTE_RECIPE_NAME = "selective_reroute"
SELECTIVE_REROUTE_RECIPE_VERSION = "p5-hybrid-rw-localized"

REROUTE_HOT_BRANCH = ActionId.REROUTE_HOT_BRANCH.value
REROUTE_SHARED_SUBPATH = ActionId.REROUTE_SHARED_SUBPATH.value
SELECTIVE_REROUTE_ACTION_IDS = {REROUTE_HOT_BRANCH, REROUTE_SHARED_SUBPATH}

DAMAGE_MODE_BRANCH_SUBTREE = "branch_subtree"
REPAIR_MODE_AUTO = "auto"
REPAIR_MODE_TARGETED_PINS = "targeted_pins_auto_delay"
REPAIR_MODE_TARGETED_NETS = "targeted_nets_delay"
SUPPORTED_DAMAGE_MODES = {DAMAGE_MODE_BRANCH_SUBTREE}
SUPPORTED_REPAIR_MODES = {
    REPAIR_MODE_AUTO,
    REPAIR_MODE_TARGETED_PINS,
    REPAIR_MODE_TARGETED_NETS,
}

UNSUPPORTED_REROUTE_ACTION = "unsupported_reroute_action"
UNSUPPORTED_REROUTE_PARAM = "unsupported_reroute_param"
INVALID_DAMAGE_MODE = "invalid_damage_mode"
INVALID_REPAIR_MODE = "invalid_repair_mode"
INVALID_REROUTE_LIMIT = "invalid_reroute_limit"
EMPTY_REROUTE_SCOPE = "empty_reroute_scope"
UNRESOLVED_REROUTE_SCOPE = "unresolved_reroute_scope"
AMBIGUOUS_REROUTE_SCOPE = "ambiguous_reroute_scope"
CLOCK_OR_STATIC_REROUTE_SCOPE = "clock_or_static_reroute_scope"
FIXED_ROUTE_REROUTE_SCOPE = "fixed_route_reroute_scope"
SITE_LOCAL_REROUTE_SCOPE = "site_local_reroute_scope"
HOLD_RISK_REROUTE_SCOPE = "hold_risk_reroute_scope"
NO_SHARED_REROUTE_SCOPE = "no_shared_reroute_scope"
NO_SHARED_PHYSICAL_REROUTE_SCOPE = "no_shared_physical_reroute_scope"
P6_REPLICATION_CANDIDATE = "p6_replication_candidate"
RW_ROUTE_LOCALIZATION_FAILED = "rw_route_localization_failed"
RW_UNROUTE_FAILED = "rw_unroute_failed"
RAPIDWRIGHT_CHECKPOINT_IDENTITY_MISMATCH = "rapidwright_checkpoint_identity_mismatch"
CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH = "candidate_checkpoint_identity_mismatch"
VIVADO_REPAIR_FAILED = "vivado_repair_failed"


@dataclass(frozen=True)
class SelectiveRerouteNormalizedParams:
    max_branches: int
    timeout_sec: int
    damage_mode: str = DAMAGE_MODE_BRANCH_SUBTREE
    repair_mode: str = REPAIR_MODE_AUTO
    max_subpaths: int | None = None

    def to_action_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {
            "max_branches": self.max_branches,
            "damage_mode": self.damage_mode,
            "repair_mode": self.repair_mode,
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

    def to_dict(self) -> dict[str, Any]:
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
    branch_evidence: tuple[RerouteBranchEvidence, ...]
    source_path_indexes: tuple[int, ...]
    source_path_branch_indexes: Mapping[int, tuple[int, ...]]
    reason_tags: tuple[str, ...]
    source_checkpoint_identity: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.action_id not in SELECTIVE_REROUTE_ACTION_IDS:
            raise ValueError(UNSUPPORTED_REROUTE_ACTION)
        if not self.branch_evidence or not self.source_path_indexes:
            raise ValueError(EMPTY_REROUTE_SCOPE)
        if len(self.branch_evidence) > self.normalized_params.max_branches:
            raise ValueError(INVALID_REROUTE_LIMIT)
        if not self.reason_tags:
            raise ValueError(EMPTY_REROUTE_SCOPE)

    def scope_data(self, *, rw_result: Mapping[str, Any] | None = None) -> dict[str, Any]:
        branch_evidence = [evidence.to_dict() for evidence in self.branch_evidence]
        return {
            "recipe": SELECTIVE_REROUTE_RECIPE_NAME,
            "recipe_version": SELECTIVE_REROUTE_RECIPE_VERSION,
            "action_id": self.action_id,
            "preset_ref": self.preset_ref,
            "damage_mode": self.normalized_params.damage_mode,
            "repair_mode": self.normalized_params.repair_mode,
            "timeout_sec": self.normalized_params.timeout_sec,
            "max_branches": self.normalized_params.max_branches,
            "max_subpaths": self.normalized_params.max_subpaths,
            "source_path_indexes": list(self.source_path_indexes),
            "branch_indexes": {
                str(path_index): list(branch_indexes)
                for path_index, branch_indexes in sorted(
                    self.source_path_branch_indexes.items()
                )
            },
            "selected_branch_evidence": branch_evidence,
            "route_signatures": [
                evidence.route_signature for evidence in self.branch_evidence
            ],
            "timing_evidence_net_names": [
                evidence.net_name for evidence in self.branch_evidence
            ],
            "timing_evidence_sink_pins": [
                evidence.sink_pin for evidence in self.branch_evidence
            ],
            "source_checkpoint_identity": self.source_checkpoint_identity,
            "reason_tags": list(self.reason_tags),
            "rw_localization": _json_mapping_or_none(rw_result),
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
        if request.rw_worker is None:
            return _failed_result(
                request=request,
                action_params=action_params,
                failure_reason_code=RW_ROUTE_LOCALIZATION_FAILED,
                plan=plan,
            )

        try:
            rw_response = request.rw_worker.localize_and_unroute_selective_reroute(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_id=request.action_id,
                damage_mode=plan.normalized_params.damage_mode,
                repair_mode=plan.normalized_params.repair_mode,
                branch_evidence=[evidence.to_dict() for evidence in plan.branch_evidence],
                source_checkpoint_identity=plan.source_checkpoint_identity,
            )
        except Exception:
            return _failed_result(
                request=request,
                action_params=action_params,
                failure_reason_code=RW_UNROUTE_FAILED,
                plan=plan,
            )

        rw_result = _worker_result(rw_response)
        if rw_result.get("status") != "ok":
            return _failed_result(
                request=request,
                action_params=action_params,
                failure_reason_code=_rw_rejection_reason(rw_result),
                plan=plan,
                rw_result=rw_result,
            )

        try:
            validate_selective_reroute_response(
                rw_result,
                expected_candidate_path=request.scratch_checkpoint_path,
            )
        except RwWorkerClientError:
            return _failed_result(
                request=request,
                action_params=action_params,
                failure_reason_code=CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH,
                plan=plan,
                rw_result=rw_result,
            )

        candidate_path = Path(str(rw_result["candidate_dcp_path"]))
        repair_scope = rw_result.get("repair_scope")
        if not isinstance(repair_scope, Mapping):
            return _failed_result(
                request=request,
                action_params=action_params,
                failure_reason_code=VIVADO_REPAIR_FAILED,
                plan=plan,
                rw_result=rw_result,
            )
        repair_mode = str(repair_scope.get("mode") or REPAIR_MODE_TARGETED_NETS)
        repair_nets = tuple(str(value) for value in repair_scope.get("net_names", ()))
        repair_pins = tuple(str(value) for value in repair_scope.get("pin_names", ()))

        try:
            request.vivado_session.open_checkpoint(candidate_path)
            request.vivado_session.run_route_repair(
                repair_mode=repair_mode,
                net_names=repair_nets,
                pin_names=repair_pins,
                timeout_sec=plan.normalized_params.timeout_sec,
            )
            request.vivado_session.save_checkpoint(candidate_path)
        except Exception:
            return _failed_result(
                request=request,
                action_params=action_params,
                failure_reason_code=VIVADO_REPAIR_FAILED,
                plan=plan,
                rw_result=rw_result,
            )

        provenance = _provenance(
            request=request,
            action_params=action_params,
            mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
            plan=plan,
            rw_result=rw_result,
        )
        return RecipeExecutionResult.mutated_scratch(
            scratch_checkpoint_path=candidate_path,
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
    _reject_hold_risk_if_needed(snapshot=snapshot, policy_thresholds=policy_thresholds)
    paths = tuple(_sort_paths(critical_paths))
    if not paths:
        raise ValueError(EMPTY_REROUTE_SCOPE)
    checkpoint_identity = _checkpoint_identity_to_dict(source_checkpoint_identity)
    if action_id == REROUTE_HOT_BRANCH:
        selected = _select_hot_branches(paths, normalized.max_branches)
        return _make_plan(
            action_id=action_id,
            preset_ref=preset_ref,
            normalized=normalized,
            selected=selected,
            source_checkpoint_identity=checkpoint_identity,
            reason_tags=("worst_contest_path_branch", "rw_branch_subtree_request"),
        )
    if action_id == REROUTE_SHARED_SUBPATH:
        if normalized.max_subpaths is None:
            raise ValueError(INVALID_REROUTE_LIMIT)
        candidates = _safe_branch_candidates(paths[: normalized.max_subpaths])
        selected = _repeated_physical_branches(candidates)
        if not selected:
            if _has_repeated_net_with_distinct_sinks(candidates):
                if _looks_like_p6_replication_candidate(
                    snapshot=snapshot,
                    policy_thresholds=policy_thresholds,
                ):
                    raise ValueError(P6_REPLICATION_CANDIDATE)
                raise ValueError(NO_SHARED_PHYSICAL_REROUTE_SCOPE)
            raise ValueError(NO_SHARED_REROUTE_SCOPE)
        return _make_plan(
            action_id=action_id,
            preset_ref=preset_ref,
            normalized=normalized,
            selected=selected[: normalized.max_branches],
            source_checkpoint_identity=checkpoint_identity,
            reason_tags=("shared_physical_branch", "rw_branch_subtree_request"),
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
    allowed = {"max_branches", "damage_mode", "repair_mode"}
    if action_id == REROUTE_SHARED_SUBPATH:
        allowed.add("max_subpaths")
    if set(params) - allowed:
        raise ValueError(UNSUPPORTED_REROUTE_PARAM)
    max_branches = _positive_int(params.get("max_branches"), INVALID_REROUTE_LIMIT)
    damage_mode = str(params.get("damage_mode", DAMAGE_MODE_BRANCH_SUBTREE))
    if damage_mode not in SUPPORTED_DAMAGE_MODES:
        raise ValueError(INVALID_DAMAGE_MODE)
    repair_mode = str(params.get("repair_mode", REPAIR_MODE_AUTO))
    if repair_mode not in SUPPORTED_REPAIR_MODES:
        raise ValueError(INVALID_REPAIR_MODE)
    max_subpaths = None
    if action_id == REROUTE_SHARED_SUBPATH:
        max_subpaths = _positive_int(params.get("max_subpaths"), INVALID_REROUTE_LIMIT)
    return SelectiveRerouteNormalizedParams(
        max_branches=max_branches,
        max_subpaths=max_subpaths,
        damage_mode=damage_mode,
        repair_mode=repair_mode,
        timeout_sec=_positive_int(estimated_runtime_sec, INVALID_REROUTE_LIMIT),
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
    rw_result: Mapping[str, Any] | None = None,
) -> RecipeExecutionResult:
    provenance = _provenance(
        request=request,
        action_params=action_params,
        mutation_status=RecipeMutationStatus.FAILED,
        failure_reason_code=failure_reason_code,
        plan=plan,
        rw_result=rw_result,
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
    rw_result: Mapping[str, Any] | None = None,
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
    else:
        scope_data = plan.scope_data(rw_result=rw_result)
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
        scope_digest=stable_scope_digest(
            scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
            scope_data=scope_data,
        ),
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
    return {
        "recipe": SELECTIVE_REROUTE_RECIPE_NAME,
        "recipe_version": SELECTIVE_REROUTE_RECIPE_VERSION,
        "action_id": action_id,
        "preset_ref": preset_ref,
        "damage_mode": action_params.get("damage_mode"),
        "repair_mode": action_params.get("repair_mode"),
        "timeout_sec": action_params.get("timeout_sec", estimated_runtime_sec),
        "max_branches": action_params.get("max_branches"),
        "max_subpaths": action_params.get("max_subpaths"),
        "source_path_indexes": [],
        "branch_indexes": {},
        "selected_branch_evidence": [],
        "route_signatures": [],
        "timing_evidence_net_names": [],
        "timing_evidence_sink_pins": [],
        "source_checkpoint_identity": source_checkpoint_identity,
        "reason_tags": [failure_reason_code or "reroute_planning_failed"],
        "rw_localization": None,
        "later_phase_candidate": (
            "p6_clustered_replication"
            if failure_reason_code == P6_REPLICATION_CANDIDATE
            else None
        ),
    }


def _make_plan(
    *,
    action_id: str,
    preset_ref: str | None,
    normalized: SelectiveRerouteNormalizedParams,
    selected: tuple[RerouteBranchEvidence, ...],
    source_checkpoint_identity: Mapping[str, Any] | None,
    reason_tags: tuple[str, ...],
) -> SelectiveReroutePlan:
    if not selected:
        raise ValueError(EMPTY_REROUTE_SCOPE)
    branch_indexes: dict[int, list[int]] = defaultdict(list)
    for evidence in selected:
        branch_indexes[evidence.path_index].append(evidence.branch_index)
    return SelectiveReroutePlan(
        action_id=action_id,
        preset_ref=preset_ref,
        normalized_params=normalized,
        branch_evidence=selected,
        source_path_indexes=_unique_in_order(e.path_index for e in selected),
        source_path_branch_indexes=_freeze_branch_indexes(branch_indexes),
        reason_tags=reason_tags,
        source_checkpoint_identity=source_checkpoint_identity,
    )


def _select_hot_branches(
    paths: tuple[ContestCriticalPath, ...],
    max_branches: int,
) -> tuple[RerouteBranchEvidence, ...]:
    candidates = _safe_branch_candidates(paths)
    return candidates[:max_branches]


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


def _repeated_physical_branches(
    candidates: Iterable[RerouteBranchEvidence],
) -> tuple[RerouteBranchEvidence, ...]:
    by_signature: dict[tuple[str, str], list[RerouteBranchEvidence]] = defaultdict(list)
    for evidence in candidates:
        by_signature[(evidence.net_name, evidence.sink_pin)].append(evidence)
    selected: list[RerouteBranchEvidence] = []
    for group in by_signature.values():
        if len({evidence.path_index for evidence in group}) >= 2:
            selected.extend(group)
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
    return fanout_threshold is not None and fanout_cluster_score >= fanout_threshold


def _reject_hold_risk_if_needed(
    *,
    snapshot: object | None,
    policy_thresholds: object | None,
) -> None:
    if snapshot is None or policy_thresholds is None:
        return
    strong_hold_margin = getattr(policy_thresholds, "strong_hold_margin_ns_min", None)
    hold_margin = getattr(snapshot, "hold_margin_min_ns", None)
    if strong_hold_margin is not None and (
        hold_margin is None or hold_margin < strong_hold_margin
    ):
        raise ValueError(HOLD_RISK_REROUTE_SCOPE)


def _sort_paths(paths: Iterable[ContestCriticalPath]) -> tuple[ContestCriticalPath, ...]:
    return tuple(sorted(paths, key=lambda path: (path.slack_ns, path.path_index)))


def _positive_int(value: Any, reason_code: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(reason_code)
    return value


def _is_resolved_name(name: str) -> bool:
    return isinstance(name, str) and name.strip() not in {"", "-"}


def _is_static_like_net_name(net_name: str) -> bool:
    return net_name.strip().lower() in {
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
    return pin_name.rsplit("/", 1)[0] if "/" in pin_name else pin_name


def _freeze_branch_indexes(
    branch_indexes: Mapping[int, Iterable[int]],
) -> dict[int, tuple[int, ...]]:
    return {
        path_index: tuple(sorted(set(indexes)))
        for path_index, indexes in branch_indexes.items()
    }


def _unique_in_order(values: Iterable[Any]) -> tuple[Any, ...]:
    seen: set[Any] = set()
    unique: list[Any] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        unique.append(value)
    return tuple(unique)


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


def _worker_result(response: object) -> Mapping[str, Any]:
    if isinstance(response, Mapping):
        return response
    result = getattr(response, "result", None)
    return result if isinstance(result, Mapping) else {}


def _rw_rejection_reason(result: Mapping[str, Any]) -> str:
    reason = result.get("rejection_reason") or result.get("failure_reason_code")
    if reason in {
        EMPTY_REROUTE_SCOPE,
        UNRESOLVED_REROUTE_SCOPE,
        AMBIGUOUS_REROUTE_SCOPE,
        CLOCK_OR_STATIC_REROUTE_SCOPE,
        FIXED_ROUTE_REROUTE_SCOPE,
        SITE_LOCAL_REROUTE_SCOPE,
        RAPIDWRIGHT_CHECKPOINT_IDENTITY_MISMATCH,
        CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH,
        RW_ROUTE_LOCALIZATION_FAILED,
        RW_UNROUTE_FAILED,
    }:
        return str(reason)
    return RW_ROUTE_LOCALIZATION_FAILED


def _json_mapping_or_none(value: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
    if value is None:
        return None
    return {str(key): item for key, item in dict(value).items()}

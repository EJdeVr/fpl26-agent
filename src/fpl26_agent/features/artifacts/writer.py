"""Pure payload assembly for feature extraction artifacts."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from typing import Any

from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.features import contracts


def build_production_feature_artifacts(
    *,
    feature_snapshot: Any,
    timing_truth_snapshot: Any,
    seed_pool_export: Any,
    branch_extraction_report: Any,
    anchor_resolution: Any,
    path_group_clustering: Any,
    generated_tcl: Any,
    emit_through_resolution: Any,
    seed_clustering_checkpoint: Mapping[str, Any],
    candidate_snapshot: Mapping[str, Any],
    global_context_payload: Mapping[str, Any],
    rapidwright_mapping_report: Mapping[str, Any],
    rapidwright_enrichment_report: Mapping[str, Any],
    cross_group_context_diagnostics: Mapping[str, Any],
    derived_evidence_flags_diagnostics: Mapping[str, Any],
    final_feature_matrix_builder: Callable[[Any], Mapping[str, Any]],
    diagnostics_policy: RunDiagnosticsPolicy | None = None,
) -> dict[str, Any]:
    """Build the production artifact payload mapping returned by extraction.

    The focused benchmark owns `schema_contracts.json` separately; this function
    mirrors the extraction-result artifact payloads without adding side effects.
    """

    artifacts: dict[str, Any] = {
        contracts.TIMING_TRUTH_SNAPSHOT_ARTIFACT: timing_truth_snapshot.to_dict(),
        contracts.PATH_GROUP_SEED_POOL_ARTIFACT: seed_pool_export.to_dict(),
        contracts.PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT: (
            branch_extraction_report.to_dict()
        ),
        contracts.PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_ARTIFACT: (
            anchor_resolution.to_dict()
        ),
        contracts.PATH_GROUP_GENERATED_SPECS_ARTIFACT: (
            path_group_clustering.to_dict()
        ),
        contracts.PATH_GROUP_EMIT_THROUGH_RESOLUTION_ARTIFACT: (
            emit_through_resolution.to_dict()
        ),
        contracts.PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT: _copy_json_like(
            seed_clustering_checkpoint
        ),
        contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT: _copy_json_like(
            candidate_snapshot
        ),
        contracts.GLOBAL_CONTEXT_ARTIFACT: _copy_json_like(global_context_payload),
        contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT: _copy_json_like(
            rapidwright_mapping_report
        ),
        contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT: _copy_json_like(
            rapidwright_enrichment_report
        ),
        contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT: _copy_json_like(
            cross_group_context_diagnostics
        ),
        contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT: _copy_json_like(
            derived_evidence_flags_diagnostics
        ),
        contracts.FINAL_FEATURE_MATRIX_ARTIFACT: _safe_final_feature_matrix(
            final_feature_matrix_builder,
            feature_snapshot,
        ),
    }
    artifacts[contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT] = _copy_json_like(
        feature_snapshot.to_dict()
    )
    return _project_artifacts_for_policy(
        artifacts,
        diagnostics_policy=diagnostics_policy,
    )


def _copy_json_like(value: Any) -> Any:
    return deepcopy(value)


def _safe_final_feature_matrix(
    builder: Callable[[Any], Mapping[str, Any]],
    feature_snapshot: Any,
) -> Mapping[str, Any]:
    try:
        return _copy_json_like(builder(feature_snapshot))
    except Exception as exc:
        return {
            "available": False,
            "reason": "feature_matrix_projection_failed",
            "error_type": exc.__class__.__name__,
            "message": str(exc),
        }


def _project_artifacts_for_policy(
    artifacts: Mapping[str, Any],
    *,
    diagnostics_policy: RunDiagnosticsPolicy | None,
) -> dict[str, Any]:
    if diagnostics_policy is None:
        return _copy_json_like(artifacts)
    feature_policy = diagnostics_policy.feature
    if feature_policy.write_stage_artifacts:
        return _copy_json_like(artifacts)
    return {
        name: _prune_feature_diagnostics(payload, diagnostics_policy=diagnostics_policy)
        for name, payload in artifacts.items()
    }


def _prune_feature_diagnostics(
    value: Any,
    *,
    diagnostics_policy: RunDiagnosticsPolicy,
) -> Any:
    feature_policy = diagnostics_policy.feature
    if isinstance(value, Mapping):
        pruned: dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            if _omit_feature_key(key_text, diagnostics_policy=diagnostics_policy):
                pruned[f"{key_text}_omitted_by_diagnostics_policy"] = True
                continue
            pruned[key_text] = _prune_feature_diagnostics(
                item,
                diagnostics_policy=diagnostics_policy,
            )
        return pruned
    if isinstance(value, (list, tuple)):
        cap = _list_cap_for_value(value, diagnostics_policy=diagnostics_policy)
        selected = value if cap is None else value[:cap]
        projected = [
            _prune_feature_diagnostics(item, diagnostics_policy=diagnostics_policy)
            for item in selected
        ]
        if cap is not None and len(value) > cap:
            projected.append(
                {
                    "omitted_by_diagnostics_policy": len(value) - cap,
                    "original_count": len(value),
                }
            )
        return projected
    return _copy_json_like(value)


def _omit_feature_key(
    key: str,
    *,
    diagnostics_policy: RunDiagnosticsPolicy,
) -> bool:
    feature_policy = diagnostics_policy.feature
    normalized = key.lower()
    if (
        "generated_tcl_text" in normalized
        or normalized == "raw_tcl"
    ):
        return not feature_policy.include_generated_tcl_text
    if normalized in {"segments", "branch_segments", "route_branches"}:
        return not feature_policy.include_branch_segments
    if normalized in {"pips", "nodes", "route_pips", "pip_list", "node_list"}:
        return not feature_policy.include_branch_pips_and_nodes
    if normalized in {"anchors", "anchor_candidates", "candidate_summaries"}:
        return not feature_policy.include_anchor_candidates
    if normalized in {"rejection_samples", "rejected_candidate_summaries"}:
        return not feature_policy.include_anchor_rejection_samples
    if "resolution_attempt" in normalized:
        return not feature_policy.include_emit_resolution_attempts
    if "raw_java" in normalized or "java_raw" in normalized:
        return not feature_policy.include_java_raw_reports
    if normalized in {"raw_report", "raw_report_text", "raw_worker_payload"}:
        return not (
            feature_policy.include_java_raw_reports
            or diagnostics_policy.tool.include_rw_raw_requests
            or diagnostics_policy.tool.include_rw_raw_responses
        )
    return False


def _list_cap_for_value(
    value: Any,
    *,
    diagnostics_policy: RunDiagnosticsPolicy,
) -> int | None:
    feature_policy = diagnostics_policy.feature
    if not value:
        return None
    if feature_policy.include_branch_segments and feature_policy.max_branch_segments > 0:
        return feature_policy.max_branch_segments
    if feature_policy.include_anchor_candidates and feature_policy.max_anchor_candidates > 0:
        return feature_policy.max_anchor_candidates
    if feature_policy.include_anchor_rejection_samples and feature_policy.max_rejection_samples > 0:
        return feature_policy.max_rejection_samples
    return None

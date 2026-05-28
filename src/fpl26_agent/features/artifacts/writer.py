"""Pure payload assembly for feature extraction artifacts."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from typing import Any

from fpl26_agent.features import contracts


def build_production_feature_artifacts(
    *,
    feature_snapshot: Any,
    seed_pool_export: Any,
    branch_extraction_report: Any,
    anchor_resolution: Any,
    path_group_clustering: Any,
    generated_tcl: Any,
    tcl_resolution: Any,
    seed_clustering_checkpoint: Mapping[str, Any],
    candidate_snapshot: Mapping[str, Any],
    global_context_payload: Mapping[str, Any],
    rapidwright_mapping_report: Mapping[str, Any],
    rapidwright_enrichment_report: Mapping[str, Any],
    cross_group_context_diagnostics: Mapping[str, Any],
    derived_evidence_flags_diagnostics: Mapping[str, Any],
    final_feature_matrix_builder: Callable[[Any], Mapping[str, Any]],
) -> dict[str, Any]:
    """Build the production artifact payload mapping returned by extraction.

    The focused benchmark owns `schema_contracts.json` separately; this function
    mirrors the extraction-result artifact payloads without adding side effects.
    """

    artifacts: dict[str, Any] = {
        contracts.VIVADO_CRITICAL_PATHS_ARTIFACT: seed_pool_export.to_dict(),
        contracts.PATH_GROUP_SEED_POOL_ARTIFACT: seed_pool_export.to_dict(),
        contracts.PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT: (
            branch_extraction_report.to_dict()
        ),
        contracts.PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT: anchor_resolution.to_dict(),
        contracts.PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT: (
            path_group_clustering.to_dict()
        ),
        contracts.GENERATED_PATH_GROUP_TCL_ARTIFACT: generated_tcl.to_dict(),
        contracts.GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT: tcl_resolution.to_dict(),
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
        contracts.FINAL_FEATURE_MATRIX_ARTIFACT: _copy_json_like(
            final_feature_matrix_builder(feature_snapshot)
        ),
    }
    artifacts[contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT] = _copy_json_like(
        feature_snapshot.to_dict()
    )
    return artifacts


def _copy_json_like(value: Any) -> Any:
    return deepcopy(value)

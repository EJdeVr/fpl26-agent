from __future__ import annotations

from typing import Any

GLOBAL_CONTEXT_SCHEMA_VERSION = "llm_physopt_global_context_v2"
CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION = (
    "llm_physopt_candidate_path_group_snapshot_v3"
)
PREVIOUS_ATTEMPT_RECORD_SCHEMA_VERSION = "previous_attempt_record_v1"

SCHEMA_CONTRACTS_ARTIFACT = "schema_contracts.json"
TIMING_TRUTH_SNAPSHOT_ARTIFACT = "timing_truth_snapshot.json"
CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT = "candidate_path_group_snapshot.json"
PATH_GROUP_SEED_POOL_ARTIFACT = "path_group_seed_pool_export.json"
PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT = "path_group_branch_extraction.json"
PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT = "path_group_anchor_resolution.json"
PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT = (
    "path_group_object_fallback_clusters.json"
)
GENERATED_PATH_GROUP_TCL_ARTIFACT = "path_group_generated_tcl.json"
PATH_GROUP_EMIT_THROUGH_RESOLUTION_ARTIFACT = (
    "path_group_emit_through_resolution.json"
)
PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT = (
    "path_group_seed_clustering_checkpoint.json"
)
GLOBAL_CONTEXT_ARTIFACT = "global_context.json"
RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT = "rapidwright_mapping_report.json"
RAPIDWRIGHT_ENRICHMENT_ARTIFACT = "rapidwright_enrichment.json"
CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT = "cross_group_context_diagnostics.json"
DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT = (
    "derived_evidence_flags_diagnostics.json"
)
FINAL_FEATURE_MATRIX_ARTIFACT = "final_feature_matrix.json"
FINAL_FEATURE_EXTRACTION_ARTIFACT = "final_feature_extraction.json"

FEATURE_EXTRACTION_ARTIFACT_FILENAMES = (
    SCHEMA_CONTRACTS_ARTIFACT,
    TIMING_TRUTH_SNAPSHOT_ARTIFACT,
    PATH_GROUP_SEED_POOL_ARTIFACT,
    PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT,
    PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT,
    PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT,
    GENERATED_PATH_GROUP_TCL_ARTIFACT,
    PATH_GROUP_EMIT_THROUGH_RESOLUTION_ARTIFACT,
    PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT,
    CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
    GLOBAL_CONTEXT_ARTIFACT,
    RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
    RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
    CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
    DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
    FINAL_FEATURE_MATRIX_ARTIFACT,
    FINAL_FEATURE_EXTRACTION_ARTIFACT,
)

FEATURE_EXTRACTION_ARTIFACTS_BY_CONTRACT = {
    "schema_contracts": SCHEMA_CONTRACTS_ARTIFACT,
    "timing_truth_snapshot": TIMING_TRUTH_SNAPSHOT_ARTIFACT,
    "path_group_seed_pool": PATH_GROUP_SEED_POOL_ARTIFACT,
    "path_group_branch_extraction": PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT,
    "path_group_anchor_resolution": PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT,
    "path_group_object_fallback_clusters": PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT,
    "path_group_generated_tcl": GENERATED_PATH_GROUP_TCL_ARTIFACT,
    "path_group_emit_through_resolution": PATH_GROUP_EMIT_THROUGH_RESOLUTION_ARTIFACT,
    "path_group_seed_clustering_checkpoint": (
        PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT
    ),
    "candidate_path_group_snapshot": CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
    "global_context": GLOBAL_CONTEXT_ARTIFACT,
    "rapidwright_mapping_report": RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
    "rapidwright_enrichment": RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
    "cross_group_context_diagnostics": CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
    "derived_evidence_flags_diagnostics": DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
    "final_feature_matrix": FINAL_FEATURE_MATRIX_ARTIFACT,
    "final_feature_extraction": FINAL_FEATURE_EXTRACTION_ARTIFACT,
}


class ContractValidationError(ValueError):
    """Raised when a feature-extraction contract value is malformed."""


def schema_contracts_summary() -> dict[str, Any]:
    return {
        "schema_versions": {
            "global_context": GLOBAL_CONTEXT_SCHEMA_VERSION,
            "candidate_path_group_snapshot": (
                CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
            ),
            "previous_attempt_record": PREVIOUS_ATTEMPT_RECORD_SCHEMA_VERSION,
        },
        "artifact_filenames": dict(FEATURE_EXTRACTION_ARTIFACTS_BY_CONTRACT),
        "candidate_group_id": {
            "production_format": "PG_AUTO_<zero_based_index>",
            "generated_vivado_path_group_name": "candidate_group_id",
            "supported_group_kinds": [
                "critical_path_branch_cluster",
                "exact_seed_boundary",
            ],
        },
        "path_group_creation": {
            "source": "failing_seed_path_group_creation",
            "membership": "covered paths come only from the failing seed pool",
            "clustered_tcl": "group_path -from <seed startpoints> -through <emit object> -to <seed endpoints>",
            "fallback_tcl": "group_path -from <seed startpoint> -to <seed endpoint>",
        },
    }

"""Deterministic feature extraction helpers."""

from fpl26_agent.features.contracts import (
    CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
    CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
    CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
    DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
    FINAL_FEATURE_EXTRACTION_ARTIFACT,
    FINAL_FEATURE_MATRIX_ARTIFACT,
    GLOBAL_CONTEXT_ARTIFACT,
    GLOBAL_CONTEXT_SCHEMA_VERSION,
    PREVIOUS_ATTEMPT_RECORD_SCHEMA_VERSION,
    RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
    RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
    SCHEMA_CONTRACTS_ARTIFACT,
    VIVADO_CRITICAL_PATHS_ARTIFACT,
    ContractValidationError,
)
from fpl26_agent.features.extraction import (
    EvidenceFeatureSnapshot,
    FeatureEvidenceExtractionConfig,
    FeatureEvidenceExtractionResult,
    extract_feature_evidence,
)
from fpl26_agent.features.llm_matrix import (
    LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
    LLM_GLOBAL_CONTEXT_SCHEMA_VERSION,
    build_llm_candidate_path_group_snapshot,
    build_llm_feature_matrix,
    build_llm_global_context,
)

__all__ = [
    "CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT",
    "CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION",
    "CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT",
    "DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT",
    "FINAL_FEATURE_EXTRACTION_ARTIFACT",
    "FINAL_FEATURE_MATRIX_ARTIFACT",
    "GLOBAL_CONTEXT_ARTIFACT",
    "GLOBAL_CONTEXT_SCHEMA_VERSION",
    "PREVIOUS_ATTEMPT_RECORD_SCHEMA_VERSION",
    "RAPIDWRIGHT_ENRICHMENT_ARTIFACT",
    "RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT",
    "SCHEMA_CONTRACTS_ARTIFACT",
    "VIVADO_CRITICAL_PATHS_ARTIFACT",
    "ContractValidationError",
    "EvidenceFeatureSnapshot",
    "FeatureEvidenceExtractionConfig",
    "FeatureEvidenceExtractionResult",
    "LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION",
    "LLM_GLOBAL_CONTEXT_SCHEMA_VERSION",
    "build_llm_candidate_path_group_snapshot",
    "build_llm_feature_matrix",
    "build_llm_global_context",
    "extract_feature_evidence",
]

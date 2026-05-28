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

_LAZY_EXPORTS = {
    "EvidenceFeatureSnapshot": "fpl26_agent.features.extraction",
    "FeatureProvider": "fpl26_agent.features.core.provider",
    "FeatureEvidenceExtractionConfig": "fpl26_agent.features.extraction",
    "FeatureEvidenceExtractionResult": "fpl26_agent.features.extraction",
    "extract_feature_evidence": "fpl26_agent.features.extraction",
    "LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION": (
        "fpl26_agent.features.llm_matrix"
    ),
    "LLM_GLOBAL_CONTEXT_SCHEMA_VERSION": "fpl26_agent.features.llm_matrix",
    "build_llm_candidate_path_group_snapshot": "fpl26_agent.features.llm_matrix",
    "build_llm_feature_matrix": "fpl26_agent.features.llm_matrix",
    "build_llm_global_context": "fpl26_agent.features.llm_matrix",
}


def __getattr__(name: str):
    module_name = _LAZY_EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from importlib import import_module

    value = getattr(import_module(module_name), name)
    globals()[name] = value
    return value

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
    "FeatureProvider",
    "LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION",
    "LLM_GLOBAL_CONTEXT_SCHEMA_VERSION",
    "build_llm_candidate_path_group_snapshot",
    "build_llm_feature_matrix",
    "build_llm_global_context",
    "extract_feature_evidence",
]

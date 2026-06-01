from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True)
class DesignEvidenceBundle:
    """Stable container for the current production feature stage outputs."""

    feature_snapshot: Any
    artifacts: Mapping[str, Any]
    timing_truth_snapshot: Any
    path_group_seed_pool_export: Any
    path_group_branch_extraction_report: Any
    path_group_overlap_index_diagnostics: Any
    path_group_clustering: Any
    path_group_generated_commands: Any
    path_group_emit_through_resolution: Any
    path_group_seed_clustering_checkpoint: Mapping[str, Any]
    path_group_predicate_mapping_payload: Mapping[str, Any]
    rapidwright_mapping_report: Mapping[str, Any]
    rapidwright_enrichment_report: Mapping[str, Any]
    cross_group_context_diagnostics: Mapping[str, Any]
    derived_evidence_flags_diagnostics: Mapping[str, Any]
    operation_log: tuple[Mapping[str, Any], ...]

    @classmethod
    def from_extraction_result(cls, result: Any) -> DesignEvidenceBundle:
        """Build a bundle view over the legacy extraction result without mutation."""

        return cls(
            feature_snapshot=result.feature_snapshot,
            artifacts=result.artifacts,
            timing_truth_snapshot=result.timing_truth_snapshot,
            path_group_seed_pool_export=result.path_group_seed_pool_export,
            path_group_branch_extraction_report=(
                result.path_group_branch_extraction_report
            ),
            path_group_overlap_index_diagnostics=(
                result.path_group_overlap_index_diagnostics
            ),
            path_group_clustering=result.path_group_clustering,
            path_group_generated_commands=result.path_group_generated_commands,
            path_group_emit_through_resolution=(
                result.path_group_emit_through_resolution
            ),
            path_group_seed_clustering_checkpoint=(
                result.path_group_seed_clustering_checkpoint
            ),
            path_group_predicate_mapping_payload=(
                result.path_group_predicate_mapping_payload
            ),
            rapidwright_mapping_report=result.rapidwright_mapping_report,
            rapidwright_enrichment_report=result.rapidwright_enrichment_report,
            cross_group_context_diagnostics=result.cross_group_context_diagnostics,
            derived_evidence_flags_diagnostics=(
                result.derived_evidence_flags_diagnostics
            ),
            operation_log=result.operation_log,
        )

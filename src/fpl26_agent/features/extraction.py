from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
import math
from pathlib import Path
import time
import traceback
from typing import Any

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.feature_extraction_limits import (
    feature_extraction_limits_metadata,
    validate_feature_extraction_limit,
)
from fpl26_agent.features import contracts
from fpl26_agent.features.candidate_groups import (
    BranchSplittingConfig,
    apply_branch_splitting_results,
    apply_selector_validation_to_snapshot,
    build_candidate_path_group_snapshot,
    build_selector_valid_branch_split_snapshot,
    plan_branch_splitting,
)
from fpl26_agent.features.cross_group import build_cross_group_context
from fpl26_agent.features.evidence_flags import (
    EvidenceFlagConfig,
    add_derived_evidence_flags,
)
from fpl26_agent.features.global_context import build_global_context
from fpl26_agent.features.rapidwright_mapping import (
    apply_rapidwright_enrichment_to_snapshot,
)
from fpl26_agent.features.vivado_blockers import (
    apply_vivado_blockers_to_snapshot,
    attach_vivado_blockers_to_enrichment,
    collect_candidate_group_blockers,
)
from fpl26_agent.features.vivado_congestion import collect_vivado_congestion
from fpl26_agent.features.vivado_path_groups import (
    VivadoPathGroupValidationExport,
    apply_path_group_validation_to_snapshot,
    validate_vivado_path_groups,
)
from fpl26_agent.features.vivado_timing import (
    SelectorValidationExport,
    VivadoCriticalPathExport,
    export_vivado_critical_paths,
    validate_candidate_selectors,
)
from fpl26_agent.types import CheckpointIdentity


FEATURE_EVIDENCE_SNAPSHOT_SCHEMA_VERSION = "llm_physopt_feature_snapshot_v2"
FEATURE_EVIDENCE_PRODUCER = "fpl26_agent.features.extraction"


class FeatureEvidenceExtractionError(RuntimeError):
    """Raised when the production evidence extractor violates its contracts."""


@dataclass(frozen=True)
class FeatureEvidenceExtractionConfig:
    max_paths: int = 200
    nworst: int = 10
    top_k_candidate_groups: int = 5
    selector_validation_max_paths: int = 30
    selector_validation_nworst: int = 30
    path_group_validation_max_paths: int = 20
    path_group_validation_nworst: int = 20
    timing_path_max_ordered_pins: int = 1024
    timing_path_max_ordered_cells: int = 1024
    timing_path_max_branch_records: int = 1024
    timing_path_branch_pair_scan_limit: int = 128
    timing_path_segment_fallback_limit: int = 16
    timing_path_anchor_search_limit: int = 64
    runtime_critical_path_count: int | None = None
    high_fanout_min: int = 64
    branch_splitting: BranchSplittingConfig = field(default_factory=BranchSplittingConfig)
    evidence_flags: EvidenceFlagConfig = field(default_factory=EvidenceFlagConfig)

    def __post_init__(self) -> None:
        validate_feature_extraction_limit(
            self.max_paths,
            "max_paths",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.nworst,
            "nworst",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.top_k_candidate_groups,
            "top_k_candidate_groups",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.selector_validation_max_paths,
            "selector_validation_max_paths",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.selector_validation_nworst,
            "selector_validation_nworst",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.path_group_validation_max_paths,
            "path_group_validation_max_paths",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.path_group_validation_nworst,
            "path_group_validation_nworst",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.timing_path_max_ordered_pins,
            "timing_path_max_ordered_pins",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.timing_path_max_ordered_cells,
            "timing_path_max_ordered_cells",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.timing_path_max_branch_records,
            "timing_path_max_branch_records",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.timing_path_branch_pair_scan_limit,
            "timing_path_branch_pair_scan_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.timing_path_segment_fallback_limit,
            "timing_path_segment_fallback_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.timing_path_anchor_search_limit,
            "timing_path_anchor_search_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        if self.runtime_critical_path_count is not None:
            validate_feature_extraction_limit(
                self.runtime_critical_path_count,
                "runtime_critical_path_count",
                policy_name="critical_path_count",
                exception_type=FeatureEvidenceExtractionError,
            )
        _non_negative_int(self.high_fanout_min, "high_fanout_min")

    @classmethod
    def from_runtime_config(
        cls,
        *,
        feature_extraction: FeatureExtractionConfig,
        thresholds: PolicyThresholds,
        critical_path_count: int | None = None,
    ) -> FeatureEvidenceExtractionConfig:
        max_paths = (
            feature_extraction.critical_path_count
            if critical_path_count is None
            else critical_path_count
        )
        max_paths = validate_feature_extraction_limit(
            max_paths,
            "runtime_critical_path_count",
            policy_name="critical_path_count",
            exception_type=FeatureEvidenceExtractionError,
        )
        return cls(
            max_paths=max_paths,
            nworst=min(10, max(1, max_paths)),
            top_k_candidate_groups=min(5, max(1, max_paths)),
            selector_validation_max_paths=30,
            selector_validation_nworst=30,
            path_group_validation_max_paths=20,
            path_group_validation_nworst=20,
            timing_path_max_ordered_pins=1024,
            timing_path_max_ordered_cells=1024,
            timing_path_max_branch_records=1024,
            timing_path_branch_pair_scan_limit=128,
            timing_path_segment_fallback_limit=16,
            timing_path_anchor_search_limit=64,
            runtime_critical_path_count=max_paths,
            high_fanout_min=feature_extraction.high_fanout_min,
            branch_splitting=BranchSplittingConfig(
                parent_inspection_limit=min(5, max(1, max_paths)),
            ),
            evidence_flags=EvidenceFlagConfig(
                net_delay_percent_min=(
                    thresholds.routing_dominated_net_delay_fraction_min * 100.0
                ),
                detour_ratio_min=thresholds.detour_ratio_min,
                high_fanout_min=feature_extraction.high_fanout_min,
                hold_slack_min_ns=thresholds.strong_hold_margin_ns_min,
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_paths": int(self.max_paths),
            "nworst": int(self.nworst),
            "top_k_candidate_groups": int(self.top_k_candidate_groups),
            "selector_validation": {
                "max_paths": int(self.selector_validation_max_paths),
                "nworst": int(self.selector_validation_nworst),
            },
            "path_group_validation": {
                "max_paths": int(self.path_group_validation_max_paths),
                "nworst": int(self.path_group_validation_nworst),
            },
            "timing_path_object_export": {
                "max_ordered_pins": int(self.timing_path_max_ordered_pins),
                "max_ordered_cells": int(self.timing_path_max_ordered_cells),
                "max_branch_records": int(self.timing_path_max_branch_records),
                "branch_pair_scan_limit": int(self.timing_path_branch_pair_scan_limit),
                "segment_fallback_limit": int(self.timing_path_segment_fallback_limit),
                "anchor_search_limit": int(self.timing_path_anchor_search_limit),
            },
            "runtime_critical_path_count": (
                None
                if self.runtime_critical_path_count is None
                else int(self.runtime_critical_path_count)
            ),
            "feature_extraction_limits": self.limits_metadata(),
            "high_fanout_min": int(self.high_fanout_min),
            "branch_splitting": self.branch_splitting.to_dict(),
            "derived_evidence_flags": self.evidence_flags.to_dict(),
        }

    def limits_metadata(self) -> dict[str, Any]:
        return feature_extraction_limits_metadata(
            {
                "max_paths": self.max_paths,
                "nworst": self.nworst,
                "top_k_candidate_groups": self.top_k_candidate_groups,
                "selector_validation_max_paths": self.selector_validation_max_paths,
                "selector_validation_nworst": self.selector_validation_nworst,
                "path_group_validation_max_paths": (
                    self.path_group_validation_max_paths
                ),
                "path_group_validation_nworst": self.path_group_validation_nworst,
                "timing_path_max_ordered_pins": self.timing_path_max_ordered_pins,
                "timing_path_max_ordered_cells": self.timing_path_max_ordered_cells,
                "timing_path_max_branch_records": self.timing_path_max_branch_records,
                "timing_path_branch_pair_scan_limit": self.timing_path_branch_pair_scan_limit,
                "timing_path_segment_fallback_limit": self.timing_path_segment_fallback_limit,
                "timing_path_anchor_search_limit": self.timing_path_anchor_search_limit,
                "runtime_critical_path_count": self.runtime_critical_path_count,
            },
            source=FEATURE_EVIDENCE_PRODUCER,
        )


@dataclass(frozen=True)
class EvidenceFeatureSnapshot:
    benchmark_id: str
    global_context: Mapping[str, Any]
    candidate_path_group_snapshot: Mapping[str, Any]
    schema_version: str = FEATURE_EVIDENCE_SNAPSHOT_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "benchmark_id": self.benchmark_id,
            "global_context": _copy_json_like(self.global_context),
            "candidate_path_group_snapshot": _copy_json_like(
                self.candidate_path_group_snapshot
            ),
        }


@dataclass(frozen=True)
class FeatureEvidenceExtractionResult:
    feature_snapshot: EvidenceFeatureSnapshot
    artifacts: Mapping[str, Any]
    vivado_critical_path_export: VivadoCriticalPathExport
    selector_validation_export: SelectorValidationExport
    path_group_validation_export: VivadoPathGroupValidationExport
    rapidwright_mapping_report: Mapping[str, Any]
    rapidwright_enrichment_report: Mapping[str, Any]
    vivado_blocker_report: Mapping[str, Any]
    branch_splitting_report: Mapping[str, Any]
    cross_group_context_diagnostics: Mapping[str, Any]
    derived_evidence_flags_diagnostics: Mapping[str, Any]
    operation_log: tuple[Mapping[str, Any], ...]


def extract_feature_evidence(
    *,
    benchmark_id: str,
    iteration: int,
    target_clock: str,
    checkpoint_identity: CheckpointIdentity | Mapping[str, Any],
    vivado_session: Any,
    rw_worker: Any,
    config: FeatureEvidenceExtractionConfig | Mapping[str, Any] | None = None,
    previous_attempts: Sequence[Mapping[str, Any]] = (),
    vivado_congestion_report_path: Path | None = None,
    timeline: Any | None = None,
) -> FeatureEvidenceExtractionResult:
    """Build the production evidence-first feature snapshot from live sessions."""

    extraction_config = _coerce_config(config)
    benchmark_id = _non_empty_string(benchmark_id, "benchmark_id")
    target_clock = _non_empty_string(target_clock, "target_clock")
    if not isinstance(iteration, int) or isinstance(iteration, bool) or iteration < 0:
        raise FeatureEvidenceExtractionError("iteration must be a non-negative integer")
    checkpoint = _checkpoint_payload(checkpoint_identity)
    checkpoint_id = _checkpoint_id(checkpoint, iteration=iteration)
    operations: list[dict[str, Any]] = []

    def timed_operation(operation: str, details: Mapping[str, Any] | None = None):
        return _timed_operation(
            operations,
            operation,
            timeline=timeline,
            details=details,
        )

    with timed_operation(
        "export_vivado_critical_paths",
        {
            "target_clock": target_clock,
            "max_paths": extraction_config.max_paths,
            "nworst": extraction_config.nworst,
            "branch_pair_scan_limit": (
                extraction_config.timing_path_branch_pair_scan_limit
            ),
            "segment_fallback_limit": (
                extraction_config.timing_path_segment_fallback_limit
            ),
        },
    ):
        critical_path_export = export_vivado_critical_paths(
            vivado_session,
            target_clock,
            max_paths=extraction_config.max_paths,
            nworst=extraction_config.nworst,
            timing_path_max_ordered_pins=extraction_config.timing_path_max_ordered_pins,
            timing_path_max_ordered_cells=extraction_config.timing_path_max_ordered_cells,
            timing_path_max_branch_records=extraction_config.timing_path_max_branch_records,
            timing_path_branch_pair_scan_limit=extraction_config.timing_path_branch_pair_scan_limit,
            timing_path_segment_fallback_limit=extraction_config.timing_path_segment_fallback_limit,
            timing_path_anchor_search_limit=extraction_config.timing_path_anchor_search_limit,
        )

    with timed_operation(
        "build_candidate_path_group_snapshot",
        {"top_k_candidate_groups": extraction_config.top_k_candidate_groups},
    ):
        candidate_snapshot = build_candidate_path_group_snapshot(
            critical_path_export,
            iteration=iteration,
            top_k=extraction_config.top_k_candidate_groups,
        )

    with timed_operation(
        "validate_candidate_selectors",
        {
            "max_paths": extraction_config.selector_validation_max_paths,
            "nworst": extraction_config.selector_validation_nworst,
            "candidate_group_count": _candidate_group_count(candidate_snapshot),
        },
    ):
        selector_validation_export = validate_candidate_selectors(
            vivado_session,
            candidate_snapshot,
            max_paths=extraction_config.selector_validation_max_paths,
            nworst=extraction_config.selector_validation_nworst,
            timing_path_max_ordered_pins=extraction_config.timing_path_max_ordered_pins,
            timing_path_max_ordered_cells=extraction_config.timing_path_max_ordered_cells,
            timing_path_max_branch_records=extraction_config.timing_path_max_branch_records,
            timing_path_branch_pair_scan_limit=extraction_config.timing_path_branch_pair_scan_limit,
            timing_path_segment_fallback_limit=extraction_config.timing_path_segment_fallback_limit,
            timing_path_anchor_search_limit=extraction_config.timing_path_anchor_search_limit,
        )
        candidate_snapshot = apply_selector_validation_to_snapshot(
            candidate_snapshot,
            selector_validation_export,
        )

    with timed_operation(
        "validate_vivado_path_groups",
        {
            "max_paths": extraction_config.path_group_validation_max_paths,
            "nworst": extraction_config.path_group_validation_nworst,
            "candidate_group_count": _candidate_group_count(candidate_snapshot),
        },
    ):
        path_group_validation_export = validate_vivado_path_groups(
            vivado_session,
            candidate_snapshot,
            max_paths=extraction_config.path_group_validation_max_paths,
            nworst=extraction_config.path_group_validation_nworst,
        )
        candidate_snapshot = apply_path_group_validation_to_snapshot(
            candidate_snapshot,
            path_group_validation_export,
        )

    with timed_operation(
        "build_global_context",
        {"target_clock": target_clock, "checkpoint_id": checkpoint_id},
    ):
        global_context_payload = build_global_context(
            vivado_session,
            target_clock=target_clock,
            checkpoint_id=checkpoint_id,
            vivado_path_export=critical_path_export,
            previous_attempts=previous_attempts,
        )
        _attach_feature_extraction_limits(global_context_payload, extraction_config)
        global_context_payload["vivado_congestion_summary"] = collect_vivado_congestion(
            vivado_session,
            raw_report_path=vivado_congestion_report_path,
        )

    with timed_operation(
        "enrich_candidate_path_groups",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        candidate_snapshot, rapidwright_mapping_report, rapidwright_enrichment_report = (
            _enrich_and_apply(
                rw_worker=rw_worker,
                checkpoint_identity=checkpoint_identity,
                candidate_snapshot=candidate_snapshot,
                critical_path_export=critical_path_export,
                high_fanout_min=extraction_config.high_fanout_min,
                global_context_payload=global_context_payload,
            )
        )
        vivado_blocker_report = _collect_and_apply_blockers(
            vivado_session=vivado_session,
            checkpoint_identity=checkpoint_identity,
            candidate_snapshot=candidate_snapshot,
            critical_path_export=critical_path_export,
        )
        _apply_candidate_group_blocker_summary(
            global_context_payload,
            vivado_blocker_report,
        )
        rapidwright_enrichment_report = attach_vivado_blockers_to_enrichment(
            rapidwright_enrichment_report,
            vivado_blocker_report,
        )
        candidate_snapshot = apply_vivado_blockers_to_snapshot(
            candidate_snapshot,
            vivado_blocker_report,
        )

    with timed_operation(
        "plan_branch_splitting",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        branch_plan = plan_branch_splitting(
            candidate_snapshot,
            vivado_path_export=critical_path_export,
            rapidwright_enrichment_report=rapidwright_enrichment_report,
            top_k=extraction_config.top_k_candidate_groups,
            selector_validation_max_paths=extraction_config.selector_validation_max_paths,
            selector_validation_nworst=extraction_config.selector_validation_nworst,
            config=extraction_config.branch_splitting,
        )
        branch_splitting_report = branch_plan.report

    split_groups = branch_plan.split_candidate_snapshot.get("candidate_path_groups", [])
    if isinstance(split_groups, list) and split_groups:
        with timed_operation(
            "validate_branch_split_selectors",
            {"candidate_group_count": len(split_groups)},
        ):
            split_selector_validation_export = validate_candidate_selectors(
                vivado_session,
                branch_plan.split_candidate_snapshot,
                max_paths=extraction_config.selector_validation_max_paths,
                nworst=extraction_config.selector_validation_nworst,
                timing_path_max_ordered_pins=extraction_config.timing_path_max_ordered_pins,
                timing_path_max_ordered_cells=extraction_config.timing_path_max_ordered_cells,
                timing_path_max_branch_records=extraction_config.timing_path_max_branch_records,
                timing_path_branch_pair_scan_limit=extraction_config.timing_path_branch_pair_scan_limit,
                timing_path_segment_fallback_limit=extraction_config.timing_path_segment_fallback_limit,
                timing_path_anchor_search_limit=extraction_config.timing_path_anchor_search_limit,
            )
            selector_valid_split_snapshot = build_selector_valid_branch_split_snapshot(
                branch_plan.split_candidate_snapshot,
                split_selector_validation_export,
            )
        selector_valid_groups = selector_valid_split_snapshot.get(
            "candidate_path_groups",
            [],
        )
        if isinstance(selector_valid_groups, list) and selector_valid_groups:
            with timed_operation(
                "validate_branch_split_path_groups",
                {"candidate_group_count": len(selector_valid_groups)},
            ):
                split_path_group_validation_export = validate_vivado_path_groups(
                    vivado_session,
                    selector_valid_split_snapshot,
                    max_paths=extraction_config.path_group_validation_max_paths,
                    nworst=extraction_config.path_group_validation_nworst,
                )
                selector_valid_split_snapshot = apply_path_group_validation_to_snapshot(
                    selector_valid_split_snapshot,
                    split_path_group_validation_export,
                )
        else:
            split_path_group_validation_export = VivadoPathGroupValidationExport(
                target_clock=branch_plan.split_candidate_snapshot["target_clock"],
                max_paths_requested=extraction_config.path_group_validation_max_paths,
                nworst_requested=extraction_config.path_group_validation_nworst,
                results=(),
            )

        previous_candidate_ids = _candidate_group_ids(candidate_snapshot)
        with timed_operation(
            "apply_branch_splitting_results",
            {
                "candidate_group_count_before": len(previous_candidate_ids),
                "split_candidate_group_count": len(split_groups),
            },
        ):
            branch_result = apply_branch_splitting_results(
                candidate_snapshot,
                branch_splitting_report=branch_splitting_report,
                selector_valid_split_snapshot=selector_valid_split_snapshot,
                split_selector_validation_export=split_selector_validation_export,
                split_path_group_validation_export=split_path_group_validation_export.to_dict(),
                top_k=extraction_config.top_k_candidate_groups,
            )
            branch_splitting_report = branch_result.report
            candidate_snapshot = branch_result.candidate_path_group_snapshot
            replacement_applied = (
                _candidate_group_ids(candidate_snapshot) != previous_candidate_ids
            )

        if replacement_applied:
            with timed_operation(
                "validate_final_candidate_selectors",
                {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
            ):
                selector_validation_export = validate_candidate_selectors(
                    vivado_session,
                    candidate_snapshot,
                    max_paths=extraction_config.selector_validation_max_paths,
                    nworst=extraction_config.selector_validation_nworst,
                    timing_path_max_ordered_pins=extraction_config.timing_path_max_ordered_pins,
                    timing_path_max_ordered_cells=extraction_config.timing_path_max_ordered_cells,
                    timing_path_max_branch_records=extraction_config.timing_path_max_branch_records,
                    timing_path_branch_pair_scan_limit=extraction_config.timing_path_branch_pair_scan_limit,
                    timing_path_segment_fallback_limit=extraction_config.timing_path_segment_fallback_limit,
                    timing_path_anchor_search_limit=extraction_config.timing_path_anchor_search_limit,
                )
                candidate_snapshot = apply_selector_validation_to_snapshot(
                    candidate_snapshot,
                    selector_validation_export,
                )
            with timed_operation(
                "validate_final_vivado_path_groups",
                {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
            ):
                path_group_validation_export = validate_vivado_path_groups(
                    vivado_session,
                    candidate_snapshot,
                    max_paths=extraction_config.path_group_validation_max_paths,
                    nworst=extraction_config.path_group_validation_nworst,
                )
                candidate_snapshot = apply_path_group_validation_to_snapshot(
                    candidate_snapshot,
                    path_group_validation_export,
                )
            with timed_operation(
                "enrich_final_candidate_path_groups",
                {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
            ):
                candidate_snapshot, rapidwright_mapping_report, rapidwright_enrichment_report = (
                    _enrich_and_apply(
                        rw_worker=rw_worker,
                        checkpoint_identity=checkpoint_identity,
                        candidate_snapshot=candidate_snapshot,
                        critical_path_export=critical_path_export,
                        high_fanout_min=extraction_config.high_fanout_min,
                        global_context_payload=global_context_payload,
                    )
                )
                vivado_blocker_report = _collect_and_apply_blockers(
                    vivado_session=vivado_session,
                    checkpoint_identity=checkpoint_identity,
                    candidate_snapshot=candidate_snapshot,
                    critical_path_export=critical_path_export,
                )
                _apply_candidate_group_blocker_summary(
                    global_context_payload,
                    vivado_blocker_report,
                )
                rapidwright_enrichment_report = attach_vivado_blockers_to_enrichment(
                    rapidwright_enrichment_report,
                    vivado_blocker_report,
                )
                candidate_snapshot = apply_vivado_blockers_to_snapshot(
                    candidate_snapshot,
                    vivado_blocker_report,
                )

    with timed_operation(
        "build_cross_group_context",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        cross_group_result = build_cross_group_context(
            snapshot=candidate_snapshot,
            rapidwright_enrichment=rapidwright_enrichment_report,
            global_context=global_context_payload,
        )
        candidate_snapshot = cross_group_result.candidate_path_group_snapshot
        cross_group_context_diagnostics = cross_group_result.diagnostics

    with timed_operation(
        "add_derived_evidence_flags",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        evidence_flag_result = add_derived_evidence_flags(
            snapshot=candidate_snapshot,
            global_context=global_context_payload,
            config=extraction_config.evidence_flags,
        )
        candidate_snapshot = evidence_flag_result.candidate_path_group_snapshot
        derived_evidence_flags_diagnostics = evidence_flag_result.diagnostics

    with timed_operation(
        "validate_evidence_bundle",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        _validate_evidence_bundle(global_context_payload, candidate_snapshot)
    feature_snapshot = EvidenceFeatureSnapshot(
        benchmark_id=benchmark_id,
        global_context=global_context_payload,
        candidate_path_group_snapshot=candidate_snapshot,
    )
    with timed_operation("build_artifact_payloads"):
        artifacts = {
            contracts.VIVADO_CRITICAL_PATHS_ARTIFACT: critical_path_export.to_dict(),
            contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT: _copy_json_like(candidate_snapshot),
            contracts.SELECTOR_VALIDATION_ARTIFACT: selector_validation_export.to_dict(),
            contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT: path_group_validation_export.to_dict(),
            contracts.GLOBAL_CONTEXT_ARTIFACT: _copy_json_like(global_context_payload),
            contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT: _copy_json_like(
                rapidwright_mapping_report
            ),
            contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT: _copy_json_like(
                rapidwright_enrichment_report
            ),
            contracts.BRANCH_SPLITTING_REPORT_ARTIFACT: _copy_json_like(
                branch_splitting_report
            ),
            contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT: _copy_json_like(
                cross_group_context_diagnostics
            ),
            contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT: _copy_json_like(
                derived_evidence_flags_diagnostics
            ),
        }
    return FeatureEvidenceExtractionResult(
        feature_snapshot=feature_snapshot,
        artifacts=artifacts,
        vivado_critical_path_export=critical_path_export,
        selector_validation_export=selector_validation_export,
        path_group_validation_export=path_group_validation_export,
        rapidwright_mapping_report=rapidwright_mapping_report,
        rapidwright_enrichment_report=rapidwright_enrichment_report,
        vivado_blocker_report=vivado_blocker_report,
        branch_splitting_report=branch_splitting_report,
        cross_group_context_diagnostics=cross_group_context_diagnostics,
        derived_evidence_flags_diagnostics=derived_evidence_flags_diagnostics,
        operation_log=tuple(operations),
    )


def _enrich_and_apply(
    *,
    rw_worker: Any,
    checkpoint_identity: CheckpointIdentity | Mapping[str, Any],
    candidate_snapshot: Mapping[str, Any],
    critical_path_export: VivadoCriticalPathExport,
    high_fanout_min: int,
    global_context_payload: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    response = rw_worker.enrich_candidate_path_groups(
        checkpoint=checkpoint_identity,
        candidate_path_group_snapshot=candidate_snapshot,
        vivado_path_export=critical_path_export,
        mapping_only=False,
        high_fanout_min=high_fanout_min,
        vivado_congestion_summary=global_context_payload.get(
            "vivado_congestion_summary"
        ),
    )
    enrichment_report = dict(response.result)
    route_pressure_summary = enrichment_report.get(
        "rapidwright_routing_pressure_summary"
    )
    if isinstance(route_pressure_summary, dict):
        global_context_payload["rapidwright_routing_pressure_summary"] = (
            route_pressure_summary
        )
    _apply_rapidwright_global_context_summaries(
        global_context_payload,
        enrichment_report,
    )
    mapping_report = enrichment_report.get("mapping_report")
    if not isinstance(mapping_report, dict):
        raise FeatureEvidenceExtractionError(
            "RapidWright enrichment response did not include mapping_report"
        )
    return (
        apply_rapidwright_enrichment_to_snapshot(
            candidate_snapshot,
            enrichment_report,
        ),
        dict(mapping_report),
        enrichment_report,
    )


def _collect_and_apply_blockers(
    *,
    vivado_session: Any,
    checkpoint_identity: CheckpointIdentity | Mapping[str, Any],
    candidate_snapshot: Mapping[str, Any],
    critical_path_export: VivadoCriticalPathExport,
) -> dict[str, Any]:
    return collect_candidate_group_blockers(
        vivado_session,
        checkpoint=checkpoint_identity,
        candidate_path_group_snapshot=candidate_snapshot,
        vivado_path_export=critical_path_export,
    )


def _apply_rapidwright_global_context_summaries(
    global_context_payload: dict[str, Any],
    enrichment_report: Mapping[str, Any],
) -> None:
    groups = enrichment_report.get("candidate_groups", [])
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        groups = []
    summary = enrichment_report.get("summary", {})
    if not isinstance(summary, Mapping):
        summary = {}

    hot_nets_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    high_fanout_min: int | None = None
    for group in groups:
        if not isinstance(group, Mapping):
            continue
        group_id = group.get("candidate_group_id")
        fanout = group.get("fanout")
        fanout_details = group.get("fanout_details")
        if isinstance(fanout_details, Mapping):
            raw_threshold = fanout_details.get("high_fanout_min")
            if isinstance(raw_threshold, int) and not isinstance(raw_threshold, bool):
                high_fanout_min = raw_threshold
        if not isinstance(fanout, Mapping):
            continue
        for item in fanout.get("top_hot_nets", []):
            if not isinstance(item, Mapping):
                continue
            net = item.get("net")
            if not isinstance(net, str) or not net:
                continue
            key = (str(group_id), net)
            hot_net = dict(item)
            hot_net["candidate_group_id"] = str(group_id)
            hot_nets_by_key[key] = hot_net
    top_hot_nets = sorted(
        hot_nets_by_key.values(),
        key=lambda item: (
            -_int_for_sort(item.get("critical_group_coverage")),
            -_int_for_sort(item.get("fanout")),
            str(item.get("candidate_group_id", "")),
            str(item.get("net", "")),
        ),
    )[:10]
    global_context_payload["global_fanout_context"] = {
        "source": "RapidWright netlist/connectivity",
        "scope": "emitted_candidate_path_groups",
        "computed": True,
        "definition": (
            "Bounded fanout summary over emitted candidate path groups; "
            "not an all-design high-fanout net dump."
        ),
        "high_fanout_min": high_fanout_min,
        "candidate_group_count": len(groups),
        "groups_with_hot_fanout_nets": _int_for_sort(
            summary.get("groups_with_hot_fanout_nets")
        ),
        "total_hot_fanout_nets": _int_for_sort(summary.get("total_hot_fanout_nets")),
        "top_high_fanout_nets": top_hot_nets,
    }

    physical_pressure = dict(global_context_payload.get("physical_pressure", {}))
    placement = dict(physical_pressure.get("placement", {}))
    placement["candidate_group_geometry"] = {
        "source": "RapidWright resolved emitted candidate-group objects",
        "scope": "emitted_candidate_path_groups",
        "candidate_group_count": len(groups),
        "groups_with_complete_endpoint_geometry": _int_for_sort(
            summary.get("groups_with_complete_endpoint_geometry")
        ),
        "groups_with_geometry_diagnostics": _int_for_sort(
            summary.get("groups_with_geometry_diagnostics")
        ),
    }
    physical_pressure["placement"] = placement
    global_context_payload["physical_pressure"] = physical_pressure


def _apply_candidate_group_blocker_summary(
    global_context_payload: dict[str, Any],
    blocker_report: Mapping[str, Any],
) -> None:
    groups = blocker_report.get("candidate_groups", [])
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        groups = []
    totals = {
        "dont_touch_cells": 0,
        "mark_debug_nets": 0,
        "lock_pins_luts": 0,
        "loc_fixed_cells": 0,
        "bel_fixed_cells": 0,
    }
    pblocks: set[str] = set()
    for group in groups:
        if not isinstance(group, Mapping):
            continue
        blockers = group.get("blockers")
        if not isinstance(blockers, Mapping):
            continue
        for key in totals:
            totals[key] += _int_for_sort(blockers.get(key))
        for pblock in blockers.get("pblocks_overlapped", []):
            if isinstance(pblock, str) and pblock:
                pblocks.add(pblock)
    global_context_payload["optimization_blockers"] = {
        "source": "Vivado properties + RapidWright object metadata",
        "scope": "emitted_candidate_path_groups",
        "computed": True,
        "definition": (
            "Bounded blocker summary over emitted candidate path groups; "
            "target-clock-wide blocker membership is not inferred."
        ),
        "candidate_group_count": len(groups),
        "dont_touch_cells_in_candidate_groups": totals["dont_touch_cells"],
        "mark_debug_nets_in_candidate_groups": totals["mark_debug_nets"],
        "lock_pins_luts_in_candidate_groups": totals["lock_pins_luts"],
        "loc_fixed_cells_in_candidate_groups": totals["loc_fixed_cells"],
        "bel_fixed_cells_in_candidate_groups": totals["bel_fixed_cells"],
        "pblocks_overlapped_by_candidate_groups": sorted(pblocks)[:10],
    }


def _attach_feature_extraction_limits(
    global_context_payload: dict[str, Any],
    extraction_config: FeatureEvidenceExtractionConfig,
) -> None:
    analysis_scope = global_context_payload.get("analysis_scope")
    if not isinstance(analysis_scope, Mapping):
        raise FeatureEvidenceExtractionError("global_context.analysis_scope missing")
    updated_scope = dict(analysis_scope)
    updated_scope["feature_extraction_limits"] = extraction_config.limits_metadata()
    global_context_payload["analysis_scope"] = updated_scope


def _int_for_sort(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _coerce_config(
    config: FeatureEvidenceExtractionConfig | Mapping[str, Any] | None,
) -> FeatureEvidenceExtractionConfig:
    if config is None:
        return FeatureEvidenceExtractionConfig()
    if isinstance(config, FeatureEvidenceExtractionConfig):
        return config
    if not isinstance(config, Mapping):
        raise FeatureEvidenceExtractionError("config must be a mapping or config object")
    branch_raw = config.get("branch_splitting")
    branch_config = (
        branch_raw
        if isinstance(branch_raw, BranchSplittingConfig)
        else BranchSplittingConfig(
            parent_inspection_limit=_optional_positive_int(
                _mapping_value(branch_raw, "parent_inspection_limit"),
                "branch_splitting.parent_inspection_limit",
            )
        )
    )
    flags_raw = config.get("derived_evidence_flags") or config.get("evidence_flags")
    evidence_config = (
        flags_raw
        if isinstance(flags_raw, EvidenceFlagConfig)
        else EvidenceFlagConfig(
            **{
                key: value
                for key, value in dict(flags_raw or {}).items()
                if key in EvidenceFlagConfig().to_dict()
            }
        )
    )
    return FeatureEvidenceExtractionConfig(
        max_paths=_limit_config_value(config.get("max_paths", 200), "max_paths"),
        nworst=_limit_config_value(config.get("nworst", 10), "nworst"),
        top_k_candidate_groups=_limit_config_value(
            config.get("top_k_candidate_groups", 5),
            "top_k_candidate_groups",
        ),
        selector_validation_max_paths=_limit_config_value(
            _nested_config_value(config, "selector_validation", "max_paths", 30),
            "selector_validation_max_paths",
        ),
        selector_validation_nworst=_limit_config_value(
            _nested_config_value(config, "selector_validation", "nworst", 30),
            "selector_validation_nworst",
        ),
        path_group_validation_max_paths=_limit_config_value(
            _nested_config_value(config, "path_group_validation", "max_paths", 20),
            "path_group_validation_max_paths",
        ),
        path_group_validation_nworst=_limit_config_value(
            _nested_config_value(config, "path_group_validation", "nworst", 20),
            "path_group_validation_nworst",
        ),
        timing_path_max_ordered_pins=_limit_config_value(
            _nested_config_value(
                config,
                "timing_path_object_export",
                "max_ordered_pins",
                config.get("timing_path_max_ordered_pins", 1024),
            ),
            "timing_path_max_ordered_pins",
        ),
        timing_path_max_ordered_cells=_limit_config_value(
            _nested_config_value(
                config,
                "timing_path_object_export",
                "max_ordered_cells",
                config.get("timing_path_max_ordered_cells", 1024),
            ),
            "timing_path_max_ordered_cells",
        ),
        timing_path_max_branch_records=_limit_config_value(
            _nested_config_value(
                config,
                "timing_path_object_export",
                "max_branch_records",
                config.get("timing_path_max_branch_records", 1024),
            ),
            "timing_path_max_branch_records",
        ),
        timing_path_branch_pair_scan_limit=_limit_config_value(
            _nested_config_value(
                config,
                "timing_path_object_export",
                "branch_pair_scan_limit",
                config.get("timing_path_branch_pair_scan_limit", 128),
            ),
            "timing_path_branch_pair_scan_limit",
        ),
        timing_path_segment_fallback_limit=_limit_config_value(
            _nested_config_value(
                config,
                "timing_path_object_export",
                "segment_fallback_limit",
                config.get("timing_path_segment_fallback_limit", 16),
            ),
            "timing_path_segment_fallback_limit",
        ),
        timing_path_anchor_search_limit=_limit_config_value(
            _nested_config_value(
                config,
                "timing_path_object_export",
                "anchor_search_limit",
                config.get("timing_path_anchor_search_limit", 64),
            ),
            "timing_path_anchor_search_limit",
        ),
        runtime_critical_path_count=_optional_limit_config_value(
            config.get("runtime_critical_path_count", config.get("critical_path_count")),
            "runtime_critical_path_count",
            policy_name="critical_path_count",
        ),
        high_fanout_min=int(config.get("high_fanout_min", evidence_config.high_fanout_min)),
        branch_splitting=branch_config,
        evidence_flags=evidence_config,
    )


def _nested_config_value(
    config: Mapping[str, Any],
    section: str,
    key: str,
    default: Any,
) -> Any:
    payload = config.get(section)
    if not isinstance(payload, Mapping):
        return default
    return payload.get(key, default)


def _mapping_value(payload: Any, key: str) -> Any:
    return payload.get(key) if isinstance(payload, Mapping) else None


def _limit_config_value(
    value: Any,
    field_name: str,
    *,
    policy_name: str | None = None,
) -> int:
    return validate_feature_extraction_limit(
        value,
        field_name,
        policy_name=policy_name,
        exception_type=FeatureEvidenceExtractionError,
    )


def _optional_limit_config_value(
    value: Any,
    field_name: str,
    *,
    policy_name: str | None = None,
) -> int | None:
    if value is None:
        return None
    return _limit_config_value(value, field_name, policy_name=policy_name)


def _optional_positive_int(value: Any, field_name: str) -> int | None:
    if value is None:
        return None
    parsed = int(value)
    _positive_int(parsed, field_name)
    return parsed


def _checkpoint_payload(
    checkpoint_identity: CheckpointIdentity | Mapping[str, Any],
) -> dict[str, Any]:
    if hasattr(checkpoint_identity, "to_dict"):
        payload = checkpoint_identity.to_dict()
    elif isinstance(checkpoint_identity, Mapping):
        payload = dict(checkpoint_identity)
    else:
        raise FeatureEvidenceExtractionError("checkpoint_identity must be structured")
    _non_empty_string(payload.get("sha256"), "checkpoint_identity.sha256")
    return payload


def _checkpoint_id(checkpoint: Mapping[str, Any], *, iteration: int) -> str:
    sha256 = _non_empty_string(checkpoint.get("sha256"), "checkpoint_identity.sha256")
    return f"iter_{iteration:02d}_start_{sha256[:16]}"


@contextmanager
def _timed_operation(
    operations: list[dict[str, Any]],
    operation: str,
    *,
    timeline: Any | None,
    details: Mapping[str, Any] | None = None,
):
    event_details = {
        "producer": FEATURE_EVIDENCE_PRODUCER,
        "operation": operation,
        **dict(details or {}),
    }
    _timeline_event(
        timeline,
        "feature_extraction.step.start",
        status="started",
        details=event_details,
    )
    started = time.perf_counter()
    try:
        yield
    except Exception as exc:
        duration_sec = time.perf_counter() - started
        _record_operation(
            operations,
            operation,
            status="failed",
            duration_sec=duration_sec,
            error=exc,
        )
        _timeline_event(
            timeline,
            "feature_extraction.step.end",
            status="failed",
            duration_sec=duration_sec,
            details=event_details,
            error=exc,
            traceback_text=traceback.format_exc(),
        )
        raise
    duration_sec = time.perf_counter() - started
    _record_operation(
        operations,
        operation,
        status="ok",
        duration_sec=duration_sec,
    )
    _timeline_event(
        timeline,
        "feature_extraction.step.end",
        duration_sec=duration_sec,
        details=event_details,
    )


def _timeline_event(
    timeline: Any | None,
    event_type: str,
    *,
    status: str = "succeeded",
    duration_sec: float | None = None,
    details: Mapping[str, Any] | None = None,
    error: BaseException | None = None,
    traceback_text: str | None = None,
) -> None:
    if timeline is None:
        return
    event = getattr(timeline, "event", None)
    if not callable(event):
        return
    event(
        event_type,
        status=status,
        duration_sec=duration_sec,
        details=dict(details or {}),
        error=error,
        traceback_text=traceback_text,
    )


def _record_operation(
    operations: list[dict[str, Any]],
    operation: str,
    *,
    status: str = "ok",
    duration_sec: float | None = None,
    error: BaseException | None = None,
) -> None:
    record: dict[str, Any] = {
        "producer": FEATURE_EVIDENCE_PRODUCER,
        "operation": operation,
        "status": status,
    }
    if duration_sec is not None:
        record["duration_sec"] = round(duration_sec, 6)
    if error is not None:
        record["error"] = f"{error.__class__.__name__}: {error}"
    operations.append(record)


def _candidate_group_count(snapshot: Mapping[str, Any]) -> int:
    groups = snapshot.get("candidate_path_groups", [])
    return len(groups) if isinstance(groups, list) else 0


def _candidate_group_ids(snapshot: Mapping[str, Any]) -> list[str]:
    groups = snapshot.get("candidate_path_groups", [])
    if not isinstance(groups, list):
        return []
    result: list[str] = []
    for group in groups:
        if isinstance(group, Mapping) and isinstance(group.get("candidate_group_id"), str):
            result.append(group["candidate_group_id"])
    return result


def _validate_evidence_bundle(
    global_context_payload: Mapping[str, Any],
    candidate_snapshot: Mapping[str, Any],
) -> None:
    if global_context_payload.get("schema_version") != contracts.GLOBAL_CONTEXT_SCHEMA_VERSION:
        raise FeatureEvidenceExtractionError("global_context schema_version mismatch")
    _validate_feature_extraction_limits_payload(global_context_payload)
    if (
        candidate_snapshot.get("schema_version")
        != contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
    ):
        raise FeatureEvidenceExtractionError(
            "candidate_path_group_snapshot schema_version mismatch"
        )
    groups = candidate_snapshot.get("candidate_path_groups")
    if not isinstance(groups, list):
        raise FeatureEvidenceExtractionError("candidate_path_groups must be a list")
    current_group_id = candidate_snapshot.get("current_most_critical_group_id")
    if groups:
        group_ids = _candidate_group_ids(candidate_snapshot)
        if not isinstance(current_group_id, str) or current_group_id not in group_ids:
            raise FeatureEvidenceExtractionError(
                "current_most_critical_group_id does not name an emitted group"
            )
    cross_group_context = candidate_snapshot.get("cross_group_context")
    if not isinstance(cross_group_context, Mapping):
        raise FeatureEvidenceExtractionError("cross_group_context must be present")
    if groups and cross_group_context.get("reference_group_id") != current_group_id:
        raise FeatureEvidenceExtractionError(
            "cross_group_context.reference_group_id mismatch"
        )
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise FeatureEvidenceExtractionError(
                f"candidate_path_groups[{index}] must be an object"
            )
        _validate_final_candidate_group_shape(group, index)
        flags = group.get("derived_evidence_flags")
        if not isinstance(flags, Mapping):
            raise FeatureEvidenceExtractionError(
                f"candidate_path_groups[{index}].derived_evidence_flags missing"
            )
        for flag_name in (
            "route_dominated_by_delay_split",
            "detour_supported_by_branch_geometry",
            "congestion_overlap_present",
            "high_fanout_branch_present",
            "logic_depth_extreme_relative_to_sample",
            "hold_margin_available_for_selector",
        ):
            if not isinstance(flags.get(flag_name), bool):
                raise FeatureEvidenceExtractionError(
                    f"{group.get('candidate_group_id', index)}.{flag_name} "
                    "must be boolean"
                )
    _validate_finite_json(global_context_payload)
    _validate_finite_json(candidate_snapshot)


def _validate_final_candidate_group_shape(
    group: Mapping[str, Any],
    index: int,
) -> None:
    prefix = f"candidate_path_groups[{index}]"
    for field_name in (
        "geometry",
        "fanout",
        "congestion_and_pressure_overlap",
        "blockers",
    ):
        if not isinstance(group.get(field_name), Mapping):
            raise FeatureEvidenceExtractionError(f"{prefix}.{field_name} missing")
    route_branches = group.get("route_branches")
    if not isinstance(route_branches, Sequence) or isinstance(
        route_branches,
        (str, bytes, bytearray),
    ):
        raise FeatureEvidenceExtractionError(f"{prefix}.route_branches missing")
    selector = group.get("selector")
    if not isinstance(selector, Mapping):
        raise FeatureEvidenceExtractionError(f"{prefix}.selector missing")
    evidence_limits = group.get("evidence_limits")
    if not isinstance(evidence_limits, Mapping):
        raise FeatureEvidenceExtractionError(f"{prefix}.evidence_limits missing")
    if evidence_limits.get("source") != "Vivado timing path export":
        raise FeatureEvidenceExtractionError(f"{prefix}.evidence_limits.source mismatch")
    if not isinstance(evidence_limits.get("source_limited"), bool):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.source_limited must be boolean"
        )
    branch_extraction = evidence_limits.get("branch_extraction")
    if not isinstance(branch_extraction, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.branch_extraction missing"
        )
    if branch_extraction.get("source") != "Vivado timing path adjacent pin pairs":
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.branch_extraction.source mismatch"
        )
    if not isinstance(branch_extraction.get("source_limited"), bool):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.branch_extraction.source_limited must be boolean"
        )
    path_group_validation = selector.get("path_group_validation")
    if not isinstance(path_group_validation, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.selector.path_group_validation missing"
        )
    status = path_group_validation.get("status")
    generated_tcl = selector.get("generated_group_path_tcl")
    validation_ready = (
        status == "ok"
        and path_group_validation.get("created") is True
        and path_group_validation.get("report_timing_group_succeeded") is True
        and isinstance(path_group_validation.get("report_timing_path_count"), int)
        and not isinstance(
            path_group_validation.get("report_timing_path_count"),
            bool,
        )
        and path_group_validation.get("report_timing_path_count") > 0
        and path_group_validation.get("cleanup_succeeded") is True
    )
    if validation_ready:
        if not isinstance(generated_tcl, str) or not generated_tcl.strip():
            raise FeatureEvidenceExtractionError(
                f"{prefix}.selector.generated_group_path_tcl missing"
            )
    elif generated_tcl is not None:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.selector.generated_group_path_tcl must be null when "
            "path-group validation is not ready"
        )


def _validate_feature_extraction_limits_payload(
    global_context_payload: Mapping[str, Any],
) -> None:
    analysis_scope = global_context_payload.get("analysis_scope")
    if not isinstance(analysis_scope, Mapping):
        raise FeatureEvidenceExtractionError("global_context.analysis_scope missing")
    limits_payload = analysis_scope.get("feature_extraction_limits")
    if not isinstance(limits_payload, Mapping):
        raise FeatureEvidenceExtractionError(
            "global_context.analysis_scope.feature_extraction_limits missing"
        )
    if limits_payload.get("status") != "within_hard_limits":
        raise FeatureEvidenceExtractionError(
            "feature_extraction_limits.status must be within_hard_limits"
        )
    limits = limits_payload.get("limits")
    if not isinstance(limits, Mapping):
        raise FeatureEvidenceExtractionError("feature_extraction_limits.limits missing")
    required = (
        "max_paths",
        "nworst",
        "top_k_candidate_groups",
        "selector_validation_max_paths",
        "selector_validation_nworst",
        "path_group_validation_max_paths",
        "path_group_validation_nworst",
        "timing_path_max_ordered_pins",
        "timing_path_max_ordered_cells",
        "timing_path_max_branch_records",
        "timing_path_branch_pair_scan_limit",
        "timing_path_segment_fallback_limit",
        "timing_path_anchor_search_limit",
        "runtime_critical_path_count",
    )
    for field_name in required:
        entry = limits.get(field_name)
        if not isinstance(entry, Mapping):
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name} missing"
            )
        hard_max = entry.get("hard_max")
        if not isinstance(hard_max, int) or isinstance(hard_max, bool) or hard_max < 1:
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name}.hard_max invalid"
            )
        if entry.get("clamped") is not False:
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name}.clamped must be false"
            )
        requested = entry.get("requested")
        effective = entry.get("effective")
        if requested is None or effective is None:
            if entry.get("status") != "not_applicable":
                raise FeatureEvidenceExtractionError(
                    f"feature_extraction_limits.{field_name} null values require "
                    "not_applicable status"
                )
            continue
        if not isinstance(requested, int) or isinstance(requested, bool):
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name}.requested invalid"
            )
        if effective != requested:
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name} silently changed value"
            )
        if effective > hard_max:
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name}.effective exceeds hard_max"
            )


def _copy_json_like(value: Any) -> Any:
    return deepcopy(value)


def _non_empty_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FeatureEvidenceExtractionError(f"{field_name} must be a non-empty string")
    return value.strip()


def _positive_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise FeatureEvidenceExtractionError(f"{field_name} must be a positive integer")
    return value


def _non_negative_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise FeatureEvidenceExtractionError(
            f"{field_name} must be a non-negative integer"
        )
    return value


def _validate_finite_json(value: Any) -> None:
    if isinstance(value, float):
        if not math.isfinite(value):
            raise FeatureEvidenceExtractionError("feature evidence contains non-finite number")
        return
    if isinstance(value, Mapping):
        for child in value.values():
            _validate_finite_json(child)
        return
    if isinstance(value, Sequence) and not isinstance(
        value,
        (str, bytes, bytearray),
    ):
        for child in value:
            _validate_finite_json(child)

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


DiagnosticsProfile = Literal["production", "audit", "debug", "benchmark"]

VALID_DIAGNOSTICS_PROFILES = frozenset(
    ("production", "audit", "debug", "benchmark")
)

CORRECTNESS_EVIDENCE_FIELDS = (
    "checkpoint_identity",
    "lifecycle_generation",
    "design_state",
    "cache_key",
    "cache_access",
    "contest_clock_metrics",
    "validated_action_params",
    "prepared_action",
    "candidate_result",
    "recipe_provenance",
    "promotion_gate_result",
    "equivalence_result",
    "official_output_identity",
    "benchmark_summary",
)


@dataclass(frozen=True)
class ArtifactRetentionPolicy:
    save_output_dcp: bool = False
    save_scratch_dcps: bool = False
    save_rejected_candidate_dcps: bool = False
    save_failure_forensics_dcps: bool = False
    include_raw_logs: bool = False

    def __post_init__(self) -> None:
        _validate_bool_fields(
            self,
            (
                "save_output_dcp",
                "save_scratch_dcps",
                "save_rejected_candidate_dcps",
                "save_failure_forensics_dcps",
                "include_raw_logs",
            ),
        )

    def to_dict(self) -> dict[str, bool]:
        return {
            "save_output_dcp": self.save_output_dcp,
            "save_scratch_dcps": self.save_scratch_dcps,
            "save_rejected_candidate_dcps": self.save_rejected_candidate_dcps,
            "save_failure_forensics_dcps": self.save_failure_forensics_dcps,
            "include_raw_logs": self.include_raw_logs,
        }


@dataclass(frozen=True)
class FeatureDiagnosticsPolicy:
    write_stage_artifacts: bool = False
    include_operation_timeline: bool = False
    include_raw_seed_paths: bool = False
    include_branch_segments: bool = False
    include_branch_pips_and_nodes: bool = False
    include_anchor_candidates: bool = False
    include_anchor_rejection_samples: bool = False
    include_emit_resolution_attempts: bool = False
    include_generated_tcl_text: bool = False
    include_route_branch_diagnostics: bool = False
    include_fanout_diagnostics: bool = False
    include_overlap_diagnostics: bool = False
    include_java_raw_reports: bool = False
    max_branch_segments: int = 0
    max_anchor_candidates: int = 0
    max_rejection_samples: int = 0
    max_tcl_chars: int = 0
    max_raw_payload_bytes: int = 0

    def __post_init__(self) -> None:
        _validate_bool_fields(
            self,
            (
                "write_stage_artifacts",
                "include_operation_timeline",
                "include_raw_seed_paths",
                "include_branch_segments",
                "include_branch_pips_and_nodes",
                "include_anchor_candidates",
                "include_anchor_rejection_samples",
                "include_emit_resolution_attempts",
                "include_generated_tcl_text",
                "include_route_branch_diagnostics",
                "include_fanout_diagnostics",
                "include_overlap_diagnostics",
                "include_java_raw_reports",
            ),
        )
        _validate_non_negative_int_fields(
            self,
            (
                "max_branch_segments",
                "max_anchor_candidates",
                "max_rejection_samples",
                "max_tcl_chars",
                "max_raw_payload_bytes",
            ),
        )

    def to_dict(self) -> dict[str, bool | int]:
        return {
            "write_stage_artifacts": self.write_stage_artifacts,
            "include_operation_timeline": self.include_operation_timeline,
            "include_raw_seed_paths": self.include_raw_seed_paths,
            "include_branch_segments": self.include_branch_segments,
            "include_branch_pips_and_nodes": self.include_branch_pips_and_nodes,
            "include_anchor_candidates": self.include_anchor_candidates,
            "include_anchor_rejection_samples": self.include_anchor_rejection_samples,
            "include_emit_resolution_attempts": self.include_emit_resolution_attempts,
            "include_generated_tcl_text": self.include_generated_tcl_text,
            "include_route_branch_diagnostics": self.include_route_branch_diagnostics,
            "include_fanout_diagnostics": self.include_fanout_diagnostics,
            "include_overlap_diagnostics": self.include_overlap_diagnostics,
            "include_java_raw_reports": self.include_java_raw_reports,
            "max_branch_segments": self.max_branch_segments,
            "max_anchor_candidates": self.max_anchor_candidates,
            "max_rejection_samples": self.max_rejection_samples,
            "max_tcl_chars": self.max_tcl_chars,
            "max_raw_payload_bytes": self.max_raw_payload_bytes,
        }


@dataclass(frozen=True)
class RuntimeDiagnosticsPolicy:
    include_planner_trace: bool = False
    include_action_prepared_record: bool = False
    include_action_execution_record: bool = False
    include_tool_state_snapshots: bool = False

    def __post_init__(self) -> None:
        _validate_bool_fields(
            self,
            (
                "include_planner_trace",
                "include_action_prepared_record",
                "include_action_execution_record",
                "include_tool_state_snapshots",
            ),
        )

    def to_dict(self) -> dict[str, bool]:
        return {
            "include_planner_trace": self.include_planner_trace,
            "include_action_prepared_record": self.include_action_prepared_record,
            "include_action_execution_record": self.include_action_execution_record,
            "include_tool_state_snapshots": self.include_tool_state_snapshots,
        }


@dataclass(frozen=True)
class ToolDiagnosticsPolicy:
    include_vivado_tcl_scripts: bool = False
    include_vivado_stdout_tail: bool = False
    include_rw_raw_requests: bool = False
    include_rw_raw_responses: bool = False
    include_tool_timeline: bool = False
    max_tcl_chars: int = 0
    max_stdout_tail_chars: int = 0
    max_raw_payload_bytes: int = 0

    def __post_init__(self) -> None:
        _validate_bool_fields(
            self,
            (
                "include_vivado_tcl_scripts",
                "include_vivado_stdout_tail",
                "include_rw_raw_requests",
                "include_rw_raw_responses",
                "include_tool_timeline",
            ),
        )
        _validate_non_negative_int_fields(
            self,
            ("max_tcl_chars", "max_stdout_tail_chars", "max_raw_payload_bytes"),
        )

    def to_dict(self) -> dict[str, bool | int]:
        return {
            "include_vivado_tcl_scripts": self.include_vivado_tcl_scripts,
            "include_vivado_stdout_tail": self.include_vivado_stdout_tail,
            "include_rw_raw_requests": self.include_rw_raw_requests,
            "include_rw_raw_responses": self.include_rw_raw_responses,
            "include_tool_timeline": self.include_tool_timeline,
            "max_tcl_chars": self.max_tcl_chars,
            "max_stdout_tail_chars": self.max_stdout_tail_chars,
            "max_raw_payload_bytes": self.max_raw_payload_bytes,
        }


@dataclass(frozen=True)
class BenchmarkDiagnosticsPolicy:
    include_case_timeline: bool = False
    include_safety_classification: bool = True
    include_full_feature_snapshot_summary: bool = False
    include_per_call_artifacts: bool = False

    def __post_init__(self) -> None:
        _validate_bool_fields(
            self,
            (
                "include_case_timeline",
                "include_safety_classification",
                "include_full_feature_snapshot_summary",
                "include_per_call_artifacts",
            ),
        )

    def to_dict(self) -> dict[str, bool]:
        return {
            "include_case_timeline": self.include_case_timeline,
            "include_safety_classification": self.include_safety_classification,
            "include_full_feature_snapshot_summary": (
                self.include_full_feature_snapshot_summary
            ),
            "include_per_call_artifacts": self.include_per_call_artifacts,
        }


@dataclass(frozen=True)
class RunDiagnosticsPolicy:
    profile: DiagnosticsProfile = "production"
    feature: FeatureDiagnosticsPolicy = field(default_factory=FeatureDiagnosticsPolicy)
    runtime: RuntimeDiagnosticsPolicy = field(default_factory=RuntimeDiagnosticsPolicy)
    tool: ToolDiagnosticsPolicy = field(default_factory=ToolDiagnosticsPolicy)
    benchmark: BenchmarkDiagnosticsPolicy = field(default_factory=BenchmarkDiagnosticsPolicy)
    retention: ArtifactRetentionPolicy = field(default_factory=ArtifactRetentionPolicy)

    def __post_init__(self) -> None:
        if self.profile not in VALID_DIAGNOSTICS_PROFILES:
            raise ValueError(
                "RunDiagnosticsPolicy.profile must be one of: "
                + ", ".join(sorted(VALID_DIAGNOSTICS_PROFILES))
            )
        _validate_policy_type("feature", self.feature, FeatureDiagnosticsPolicy)
        _validate_policy_type("runtime", self.runtime, RuntimeDiagnosticsPolicy)
        _validate_policy_type("tool", self.tool, ToolDiagnosticsPolicy)
        _validate_policy_type("benchmark", self.benchmark, BenchmarkDiagnosticsPolicy)
        _validate_policy_type("retention", self.retention, ArtifactRetentionPolicy)

    @classmethod
    def from_profile(
        cls,
        profile: DiagnosticsProfile,
        *,
        feature: FeatureDiagnosticsPolicy | None = None,
        runtime: RuntimeDiagnosticsPolicy | None = None,
        tool: ToolDiagnosticsPolicy | None = None,
        benchmark: BenchmarkDiagnosticsPolicy | None = None,
        retention: ArtifactRetentionPolicy | None = None,
    ) -> "RunDiagnosticsPolicy":
        defaults = _profile_defaults(profile)
        return cls(
            profile=profile,
            feature=feature if feature is not None else defaults["feature"],
            runtime=runtime if runtime is not None else defaults["runtime"],
            tool=tool if tool is not None else defaults["tool"],
            benchmark=benchmark if benchmark is not None else defaults["benchmark"],
            retention=retention if retention is not None else ArtifactRetentionPolicy(),
        )

    @classmethod
    def production(
        cls,
        *,
        retention: ArtifactRetentionPolicy | None = None,
    ) -> "RunDiagnosticsPolicy":
        return cls.from_profile("production", retention=retention)

    @classmethod
    def audit(
        cls,
        *,
        retention: ArtifactRetentionPolicy | None = None,
    ) -> "RunDiagnosticsPolicy":
        return cls.from_profile("audit", retention=retention)

    @classmethod
    def debug(
        cls,
        *,
        retention: ArtifactRetentionPolicy | None = None,
    ) -> "RunDiagnosticsPolicy":
        return cls.from_profile("debug", retention=retention)

    @property
    def correctness_evidence_fields(self) -> tuple[str, ...]:
        return CORRECTNESS_EVIDENCE_FIELDS

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile,
            "feature": self.feature.to_dict(),
            "runtime": self.runtime.to_dict(),
            "tool": self.tool.to_dict(),
            "benchmark": self.benchmark.to_dict(),
            "retention": self.retention.to_dict(),
            "correctness_evidence": {
                "always_enabled": True,
                "fields": list(CORRECTNESS_EVIDENCE_FIELDS),
            },
        }


def _validate_bool_fields(obj: object, field_names: tuple[str, ...]) -> None:
    for field_name in field_names:
        if type(getattr(obj, field_name)) is not bool:
            raise ValueError(
                f"{obj.__class__.__name__}.{field_name} must be a boolean"
            )


def _validate_non_negative_int_fields(obj: object, field_names: tuple[str, ...]) -> None:
    for field_name in field_names:
        value = getattr(obj, field_name)
        if type(value) is not int or value < 0:
            raise ValueError(
                f"{obj.__class__.__name__}.{field_name} must be a non-negative integer"
            )


def _validate_policy_type(name: str, value: object, expected_type: type) -> None:
    if not isinstance(value, expected_type):
        raise ValueError(f"RunDiagnosticsPolicy.{name} must be {expected_type.__name__}")


def _profile_defaults(profile: DiagnosticsProfile) -> dict[str, Any]:
    if profile == "production":
        return {
            "feature": FeatureDiagnosticsPolicy(),
            "runtime": RuntimeDiagnosticsPolicy(),
            "tool": ToolDiagnosticsPolicy(),
            "benchmark": BenchmarkDiagnosticsPolicy(),
        }
    if profile == "audit":
        return {
            "feature": FeatureDiagnosticsPolicy(),
            "runtime": RuntimeDiagnosticsPolicy(include_tool_state_snapshots=True),
            "tool": ToolDiagnosticsPolicy(),
            "benchmark": BenchmarkDiagnosticsPolicy(include_safety_classification=True),
        }
    if profile == "benchmark":
        return {
            "feature": FeatureDiagnosticsPolicy(
                write_stage_artifacts=True,
                include_operation_timeline=True,
                include_generated_tcl_text=True,
                max_tcl_chars=20000,
            ),
            "runtime": RuntimeDiagnosticsPolicy(
                include_planner_trace=True,
                include_action_prepared_record=True,
                include_action_execution_record=True,
                include_tool_state_snapshots=True,
            ),
            "tool": ToolDiagnosticsPolicy(
                include_tool_timeline=True,
                max_stdout_tail_chars=20000,
                max_raw_payload_bytes=200000,
            ),
            "benchmark": BenchmarkDiagnosticsPolicy(
                include_case_timeline=True,
                include_safety_classification=True,
                include_full_feature_snapshot_summary=True,
                include_per_call_artifacts=True,
            ),
        }
    if profile == "debug":
        return {
            "feature": FeatureDiagnosticsPolicy(
                write_stage_artifacts=True,
                include_operation_timeline=True,
                include_raw_seed_paths=True,
                include_branch_segments=True,
                include_branch_pips_and_nodes=True,
                include_anchor_candidates=True,
                include_anchor_rejection_samples=True,
                include_emit_resolution_attempts=True,
                include_generated_tcl_text=True,
                include_route_branch_diagnostics=True,
                include_fanout_diagnostics=True,
                include_overlap_diagnostics=True,
                include_java_raw_reports=True,
                max_branch_segments=200,
                max_anchor_candidates=200,
                max_rejection_samples=200,
                max_tcl_chars=50000,
                max_raw_payload_bytes=500000,
            ),
            "runtime": RuntimeDiagnosticsPolicy(
                include_planner_trace=True,
                include_action_prepared_record=True,
                include_action_execution_record=True,
                include_tool_state_snapshots=True,
            ),
            "tool": ToolDiagnosticsPolicy(
                include_vivado_tcl_scripts=True,
                include_vivado_stdout_tail=True,
                include_rw_raw_requests=True,
                include_rw_raw_responses=True,
                include_tool_timeline=True,
                max_tcl_chars=50000,
                max_stdout_tail_chars=50000,
                max_raw_payload_bytes=500000,
            ),
            "benchmark": BenchmarkDiagnosticsPolicy(
                include_case_timeline=True,
                include_safety_classification=True,
                include_full_feature_snapshot_summary=True,
                include_per_call_artifacts=True,
            ),
        }
    return {
        "feature": FeatureDiagnosticsPolicy(),
        "runtime": RuntimeDiagnosticsPolicy(),
        "tool": ToolDiagnosticsPolicy(),
        "benchmark": BenchmarkDiagnosticsPolicy(),
    }

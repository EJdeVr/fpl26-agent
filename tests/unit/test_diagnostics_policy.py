from __future__ import annotations

from dataclasses import fields
import json

import pytest

from fpl26_agent.diagnostics import RunDiagnosticsPolicy as ReExportedRunPolicy
from fpl26_agent.diagnostics.policy import (
    ArtifactRetentionPolicy,
    BenchmarkDiagnosticsPolicy,
    FeatureDiagnosticsPolicy,
    RunDiagnosticsPolicy,
    RuntimeDiagnosticsPolicy,
    ToolDiagnosticsPolicy,
)


def test_policy_types_are_importable_from_canonical_module() -> None:
    assert ArtifactRetentionPolicy is not None
    assert BenchmarkDiagnosticsPolicy is not None
    assert FeatureDiagnosticsPolicy is not None
    assert RunDiagnosticsPolicy is not None
    assert RuntimeDiagnosticsPolicy is not None
    assert ToolDiagnosticsPolicy is not None
    assert ReExportedRunPolicy is RunDiagnosticsPolicy


def test_production_defaults_are_quiet_and_json_compatible() -> None:
    policy = RunDiagnosticsPolicy.production()

    assert policy.profile == "production"
    assert policy.retention == ArtifactRetentionPolicy()
    assert not policy.feature.write_stage_artifacts
    assert not policy.tool.include_rw_raw_requests
    assert not policy.benchmark.include_case_timeline
    assert policy.benchmark.include_safety_classification
    assert not policy.retention.save_output_dcp
    assert not policy.retention.save_scratch_dcps
    assert not policy.retention.include_raw_logs
    assert json.loads(json.dumps(policy.to_dict())) == policy.to_dict()


def test_profile_and_field_validation() -> None:
    with pytest.raises(ValueError, match="profile"):
        RunDiagnosticsPolicy(profile="unknown")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="boolean"):
        FeatureDiagnosticsPolicy(include_generated_tcl_text=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="non-negative integer"):
        ToolDiagnosticsPolicy(max_raw_payload_bytes=-1)
    with pytest.raises(ValueError, match="non-negative integer"):
        FeatureDiagnosticsPolicy(max_branch_segments=True)  # type: ignore[arg-type]


def test_nested_defaults_are_independent_between_instances() -> None:
    first = RunDiagnosticsPolicy()
    second = RunDiagnosticsPolicy()

    assert first.feature is not second.feature
    assert first.runtime is not second.runtime
    assert first.tool is not second.tool
    assert first.benchmark is not second.benchmark
    assert first.retention is not second.retention


def test_correctness_evidence_cannot_be_disabled_by_policy_fields() -> None:
    policy = RunDiagnosticsPolicy.debug()
    payload = policy.to_dict()
    field_names = {field.name for field in fields(RunDiagnosticsPolicy)}

    assert "include_correctness_evidence" not in field_names
    assert "correctness_evidence" not in field_names
    assert payload["correctness_evidence"]["always_enabled"] is True
    assert "promotion_gate_result" in policy.correctness_evidence_fields
    assert "equivalence_result" in policy.correctness_evidence_fields
    assert "benchmark_summary" in policy.correctness_evidence_fields


def test_profile_constructors_preserve_documented_profiles() -> None:
    assert RunDiagnosticsPolicy.audit().profile == "audit"
    debug_policy = RunDiagnosticsPolicy.debug()
    benchmark_policy = RunDiagnosticsPolicy.from_profile("benchmark")
    assert debug_policy.profile == "debug"
    assert debug_policy.feature.include_generated_tcl_text
    assert debug_policy.runtime.include_tool_state_snapshots
    assert benchmark_policy.profile == "benchmark"
    assert benchmark_policy.benchmark.include_case_timeline
    assert benchmark_policy.benchmark.include_per_call_artifacts
    assert benchmark_policy.runtime.include_planner_trace
    assert RunDiagnosticsPolicy.from_profile("production").profile == "production"

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from fpl26_agent.config import load_config
from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.features import contracts
from fpl26_agent.features.core import FeatureDesignState, FeatureStageCache
from fpl26_agent.features.extraction import FeatureEvidenceExtractionConfig
from fpl26_agent.features.llm_matrix import build_llm_feature_matrix
from fpl26_agent.features.vivado_timing import (
    TimingTruthSeedPathRecord,
    TimingTruthSummary,
    VivadoTimingTruthSnapshot,
)
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.runtime.measurement import CurrentMeasurement, measure_current_best
from fpl26_agent.runtime.measurement_provider import MeasurementProvider
from fpl26_agent.types import CheckpointIdentity
from tests.evidence_fixtures import evidence_feature_snapshot_object


def test_measurement_provider_is_importable() -> None:
    assert MeasurementProvider is not None


def test_measure_current_best_delegates_through_measurement_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    config = load_config()
    delegated: dict[str, Any] = {}
    sentinel = object()

    class FakeProvider:
        def __init__(self, **kwargs: Any) -> None:
            delegated["init"] = kwargs

        def get_current_measurement(self, *, previous_attempts: Any) -> object:
            delegated["previous_attempts"] = previous_attempts
            return sentinel

    import fpl26_agent.runtime.measurement_provider as measurement_provider_module

    monkeypatch.setattr(measurement_provider_module, "MeasurementProvider", FakeProvider)

    result = measure_current_best(
        vivado_session=object(),
        rw_worker=object(),
        checkpoint_identity=_checkpoint_identity(),
        benchmark_id="delegates",
        contest_clock="clk_fpl26contest",
        feature_extraction=config.feature_extraction,
        thresholds=config.policy,
        previous_attempts=(_previous_attempt(1),),
    )

    assert result is sentinel
    assert delegated["init"]["benchmark_id"] == "delegates"
    assert "extraction_fn" not in delegated["init"]
    assert delegated["init"]["diagnostics_policy"] is None
    assert delegated["previous_attempts"] == (_previous_attempt(1),)


def test_measure_current_best_can_carry_diagnostics_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = load_config()
    delegated: dict[str, Any] = {}
    policy = RunDiagnosticsPolicy.debug()
    sentinel = object()

    class FakeProvider:
        def __init__(self, **kwargs: Any) -> None:
            delegated["init"] = kwargs

        def get_current_measurement(self, *, previous_attempts: Any) -> object:
            return sentinel

    import fpl26_agent.runtime.measurement_provider as measurement_provider_module

    monkeypatch.setattr(measurement_provider_module, "MeasurementProvider", FakeProvider)

    result = measure_current_best(
        vivado_session=object(),
        rw_worker=object(),
        checkpoint_identity=_checkpoint_identity(),
        benchmark_id="delegates_policy",
        contest_clock="clk_fpl26contest",
        feature_extraction=config.feature_extraction,
        thresholds=config.policy,
        diagnostics_policy=policy,
    )

    assert result is sentinel
    assert delegated["init"]["diagnostics_policy"] is policy


def test_measurement_provider_builds_current_measurement_from_feature_evidence() -> None:
    config = load_config()
    vivado = FakeVivado()
    result = _feature_result("fixture")
    provider = MeasurementProvider(
        vivado_session=vivado,
        rw_worker=object(),
        checkpoint_identity=_checkpoint_identity(),
        benchmark_id="measurement_provider",
        contest_clock="clk_fpl26contest",
        feature_extraction=config.feature_extraction,
        thresholds=config.policy,
        extraction_fn=lambda **_: result,
        diagnostics_policy=RunDiagnosticsPolicy.from_profile("benchmark"),
    )

    measurement = provider.get_current_measurement()

    assert isinstance(measurement, CurrentMeasurement)
    assert measurement.feature_extraction_result is result
    assert measurement.feature_snapshot is result.feature_snapshot
    assert measurement.metrics.clock_name == "clk_fpl26contest"
    assert measurement.critical_paths[0].group == "clk_fpl26contest"
    assert measurement.fast_gate.ok
    assert vivado.fast_gate_calls == 1
    assert measurement.worker_features["producer"] == "fpl26_agent.features.extraction"
    assert measurement.worker_features["source_of_truth"] == "evidence_first_feature_extraction"
    assert measurement.worker_features["metrics_source"] == "global_context.baseline_timing"
    assert measurement.worker_features["critical_paths_source"] == "timing_truth_snapshot"
    assert measurement.worker_features["legacy_flat_feature_source"] is False
    assert measurement.worker_features["legacy_contest_critical_path_query_run"] is False
    assert contracts.GLOBAL_CONTEXT_ARTIFACT in measurement.worker_features["artifact_names"]
    assert measurement.worker_features["operation_log"][-1]["operation"] == "unit_extract"


def test_measurement_provider_carries_diagnostics_policy_to_feature_provider() -> None:
    config = load_config()
    policy = RunDiagnosticsPolicy.audit()
    provider = MeasurementProvider(
        vivado_session=FakeVivado(),
        rw_worker=object(),
        checkpoint_identity=_checkpoint_identity(),
        benchmark_id="measurement_provider_policy",
        contest_clock="clk_fpl26contest",
        feature_extraction=config.feature_extraction,
        thresholds=config.policy,
        extraction_fn=lambda **_: _feature_result("policy"),
        diagnostics_policy=policy,
    )

    feature_provider = provider.get_feature_provider()

    assert provider.diagnostics_policy is policy
    assert feature_provider.diagnostics_policy is policy


def test_previous_attempt_overlay_reuses_cached_design_evidence_without_mutation() -> None:
    config = load_config()
    cache = FeatureStageCache()
    vivado = FakeVivado()
    design_result = _feature_result("cached")
    calls = 0

    def extraction_fn(**_: Any) -> Any:
        nonlocal calls
        calls += 1
        return design_result

    provider = MeasurementProvider(
        vivado_session=vivado,
        rw_worker=object(),
        checkpoint_identity=_checkpoint_identity(),
        benchmark_id="overlay",
        contest_clock="clk_fpl26contest",
        feature_extraction=config.feature_extraction,
        thresholds=config.policy,
        feature_cache=cache,
        design_state=_design_state(),
        extraction_fn=extraction_fn,
    )

    first = provider.get_current_measurement(previous_attempts=(_previous_attempt(1),))
    second = provider.get_current_measurement(previous_attempts=(_previous_attempt(2),))

    assert calls == 1
    assert vivado.fast_gate_calls == 2
    assert _previous_attempts(first) == [_previous_attempt(1)]
    assert _previous_attempts(second) == [_previous_attempt(2)]
    assert design_result.feature_snapshot.global_context["previous_attempts"] == []
    assert design_result.artifacts[contracts.GLOBAL_CONTEXT_ARTIFACT]["previous_attempts"] == []
    assert first.feature_extraction_result is not design_result
    assert first.feature_extraction_result.artifacts[
        contracts.GLOBAL_CONTEXT_ARTIFACT
    ]["previous_attempts"] == [_previous_attempt(1)]
    assert first.feature_extraction_result.artifacts[
        contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT
    ]["global_context"]["previous_attempts"] == [_previous_attempt(1)]


def test_changed_design_state_or_feature_config_forces_fresh_design_evidence() -> None:
    config = load_config()
    cache = FeatureStageCache()
    calls = 0

    def extraction_fn(**_: Any) -> Any:
        nonlocal calls
        calls += 1
        return _feature_result(f"result_{calls}")

    for generation_id in (1, 2):
        MeasurementProvider(
            vivado_session=FakeVivado(),
            rw_worker=object(),
            checkpoint_identity=_checkpoint_identity(),
            benchmark_id="design_miss",
            contest_clock="clk_fpl26contest",
            feature_extraction=config.feature_extraction,
            thresholds=config.policy,
            feature_cache=cache,
            design_state=_design_state(generation_id=generation_id),
            extraction_fn=extraction_fn,
        ).get_current_measurement()

    assert calls == 2

    first_config = FeatureEvidenceExtractionConfig(
        max_paths=3,
        nworst=1,
        runtime_critical_path_count=3,
    )
    second_config = FeatureEvidenceExtractionConfig(
        max_paths=4,
        nworst=1,
        runtime_critical_path_count=3,
    )
    for feature_config in (first_config, second_config):
        MeasurementProvider(
            vivado_session=FakeVivado(),
            rw_worker=object(),
            checkpoint_identity=_checkpoint_identity(),
            benchmark_id="config_miss",
            contest_clock="clk_fpl26contest",
            feature_extraction=config.feature_extraction,
            thresholds=config.policy,
            critical_path_count=3,
            feature_evidence_config=feature_config,
            feature_cache=cache,
            design_state=_design_state(generation_id=3),
            extraction_fn=extraction_fn,
        ).get_current_measurement()

    assert calls == 4


def test_explicit_feature_evidence_config_runtime_count_remains_compatible() -> None:
    config = load_config()
    seen: dict[str, Any] = {}

    def extraction_fn(**kwargs: Any) -> Any:
        seen["config"] = kwargs["config"]
        return _feature_result("runtime_count")

    provider = MeasurementProvider(
        vivado_session=FakeVivado(),
        rw_worker=object(),
        checkpoint_identity=_checkpoint_identity(),
        benchmark_id="runtime_count",
        contest_clock="clk_fpl26contest",
        feature_extraction=config.feature_extraction,
        thresholds=config.policy,
        critical_path_count=3,
        feature_evidence_config=FeatureEvidenceExtractionConfig(
            max_paths=3,
            nworst=1,
            runtime_critical_path_count=None,
        ),
        extraction_fn=extraction_fn,
    )

    provider.get_current_measurement()

    assert seen["config"].runtime_critical_path_count == 3

    with pytest.raises(ValueError, match="does not match requested"):
        MeasurementProvider(
            vivado_session=FakeVivado(),
            rw_worker=object(),
            checkpoint_identity=_checkpoint_identity(),
            benchmark_id="runtime_count_mismatch",
            contest_clock="clk_fpl26contest",
            feature_extraction=config.feature_extraction,
            thresholds=config.policy,
            critical_path_count=3,
            feature_evidence_config=FeatureEvidenceExtractionConfig(
                max_paths=3,
                nworst=1,
                runtime_critical_path_count=4,
            ),
            extraction_fn=lambda **_: pytest.fail("extraction should not run"),
        )


def _feature_result(label: str) -> SimpleNamespace:
    snapshot = evidence_feature_snapshot_object()
    snapshot = type(snapshot)(
        benchmark_id=label,
        global_context=deepcopy(snapshot.global_context),
        candidate_path_group_snapshot=deepcopy(snapshot.candidate_path_group_snapshot),
    )
    timing_truth = _timing_truth_snapshot("clk_fpl26contest")
    return SimpleNamespace(
        feature_snapshot=snapshot,
        artifacts={
            contracts.GLOBAL_CONTEXT_ARTIFACT: deepcopy(snapshot.global_context),
            contracts.FINAL_FEATURE_MATRIX_ARTIFACT: build_llm_feature_matrix(snapshot),
            contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT: snapshot.to_dict(),
            contracts.TIMING_TRUTH_SNAPSHOT_ARTIFACT: timing_truth.to_dict(),
        },
        timing_truth_snapshot=timing_truth,
        path_group_branch_extraction_report=_branch_extraction_report(),
        path_group_generated_commands=_generated_path_group_commands(snapshot),
        operation_log=(
            {"operation": "export_timing_truth_snapshot", "status": "ok"},
            {"operation": "unit_extract", "status": "ok"},
        ),
    )


def _previous_attempt(iteration: int) -> dict[str, Any]:
    return {
        "schema_version": "previous_attempt_record_v1",
        "iteration": iteration,
        "target_candidate_group_ids": ["PG_AUTO_0"],
        "action": "physopt.runtime",
        "accepted": False,
        "global_wns_before_ns": -0.2,
        "global_wns_after_ns": -0.19,
        "global_tns_before_ns": -10.0,
        "global_tns_after_ns": -9.0,
        "per_group_result": [
            {
                "candidate_group_id": "PG_AUTO_0",
                "worst_slack_before_ns": -0.2,
                "worst_slack_after_ns": -0.19,
            }
        ],
    }


def _previous_attempts(measurement: CurrentMeasurement) -> list[dict[str, Any]]:
    return measurement.feature_snapshot.to_dict()["global_context"]["previous_attempts"]


def _checkpoint_identity() -> CheckpointIdentity:
    return CheckpointIdentity(
        path=Path("current_best.dcp"),
        byte_count=123,
        sha256="b" * 64,
    )


def _generated_path_group_commands(snapshot: Any) -> dict[str, Any]:
    candidate_snapshot = snapshot.candidate_path_group_snapshot
    groups = candidate_snapshot.get("candidate_path_groups", [])
    return {
        "schema_version": "path_group_generated_commands_v1",
        "status": "ok",
        "groups": [
            {
                "group_name": group["generated_vivado_path_group_name"],
                "from_set": list(group["from_set"]),
                "to_set": list(group["to_set"]),
                "emit_through": dict(group["emit_through"]),
                "no_through_fallback": bool(group["no_through_fallback"]),
                "group_width": int(group["group_width"]),
            }
            for group in groups
        ],
    }


def _design_state(*, generation_id: int = 1) -> FeatureDesignState:
    return FeatureDesignState(
        generation_id=generation_id,
        checkpoint=_checkpoint_identity(),
        target_clock="clk_fpl26contest",
    )


class FakeVivado:
    def __init__(self) -> None:
        self.fast_gate_calls = 0

    def query_contest_clock(self, clock_name: str) -> object:
        raise AssertionError("legacy contest clock query should not run")

    def query_contest_critical_paths(self, clock_name: str, max_paths: int) -> object:
        raise AssertionError("legacy contest critical path query should not run")

    def query_contest_clock_and_critical_paths(
        self,
        clock_name: str,
        max_paths: int,
    ) -> object:
        raise AssertionError("legacy combined timing query should not run")

    def run_fast_gate(self) -> FastGateResult:
        self.fast_gate_calls += 1
        return FastGateResult(
            route_ok=True,
            hold_pulse=HoldPulseResult(
                hold_ok=True,
                pulse_width_ok=True,
                hold_wns_ns=0.02,
                pulse_width_violations=0,
            ),
            raw_line="fixture",
        )


def _timing_truth_snapshot(clock_name: str) -> VivadoTimingTruthSnapshot:
    return VivadoTimingTruthSnapshot(
        target_clock=clock_name,
        query_mode="path_group_seed_pool",
        setup=True,
        max_paths_requested=200,
        nworst_requested=20,
        unique_pins=True,
        sort_by="slack",
        slack_lesser_than=0.0,
        slack_filter_applied_in="vivado",
        no_report_unconstrained=True,
        timing_path_max_ordered_pins=4096,
        queried_path_count=1,
        failing_path_count=1,
        filtered_non_failing_path_count=0,
        clock_period_ns=4.0,
        include_timing_summary=True,
        timing_summary=TimingTruthSummary(
            target_clock=clock_name,
            clock_period_ns=4.0,
            setup_wns_ns=-0.25,
            setup_tns_ns=-1.0,
            setup_num_failing_endpoints=1,
            hold_whs_ns=0.0,
            hold_ths_ns=0.0,
            hold_num_failing_endpoints=0,
        ),
        paths=(
            TimingTruthSeedPathRecord(
                path_rank=1,
                path_id="timing_path_0001",
                slack_ns=-0.1,
                requirement_ns=4.0,
                datapath_delay_ns=4.1,
                net_delay_ns=2.6,
                logic_delay_ns=1.5,
                net_delay_percent=63.4,
                logic_delay_percent=36.6,
                logic_levels=3,
                setup_clock_skew_ns=0.02,
                original_vivado_clock_group=clock_name,
                timing_startpoint_pin="a/C",
                timing_endpoint_pin="b/D",
                ordered_pins=("a/Q", "b/D"),
            ),
        ),
    )


def _branch_extraction_report() -> SimpleNamespace:
    return SimpleNamespace(
        to_dict=lambda: {
            "segments": [
                {
                    "path_rank": 1,
                    "segment_index": 0,
                    "net_name": "a_to_b",
                    "source_pin": "a/Q",
                    "sink_pin": "b/D",
                }
            ]
        }
    )

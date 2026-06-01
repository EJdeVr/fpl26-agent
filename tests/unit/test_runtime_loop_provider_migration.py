from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

from fpl26_agent.actions import build_default_action_registry
from fpl26_agent.config import load_config, repo_root
from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.planning import NullPlanner, PlannedAction, PlanningRequest, ScriptedPlanner
from fpl26_agent.runtime.context import RunContext, RunIdentity
from fpl26_agent.runtime.loop import run_optimizer_loop
from fpl26_agent.runtime.measurement import CurrentMeasurement
from tests.evidence_fixtures import evidence_feature_snapshot_object
from tests.unit.test_runtime_loop_fake import FakeRwWorker, FakeVivado, _promotion_gate


WORK = repo_root() / "tests" / "unit" / "_tmp_runtime_loop_provider"


def test_runtime_loop_uses_measurement_provider_factory_for_default_measurement() -> None:
    fixture = RuntimeFixture()
    try:
        provider_factory = RecordingMeasurementProviderFactory()
        planner = RecordingPlanner()

        result = run_optimizer_loop(
            fixture.context(
                planner=planner,
                measurement_provider_factory=provider_factory,
            )
        )

        assert result.stop_reason == "planner_no_action"
        assert provider_factory.instances
        instance = provider_factory.instances[0]
        assert instance.init_kwargs["lifecycle"].generation_id == 0
        assert instance.init_kwargs["feature_cache"] is not None
        assert instance.init_kwargs["diagnostics_policy"].profile == "production"
        assert instance.vivado_session.opened
        assert instance.rw_worker.reloaded
        assert instance.current_measurement_calls == [()]
        assert instance.feature_provider.planning_context_calls == 1
        assert planner.requests[0].planning_context is not None
        assert planner.requests[0].planning_context["global_features"]["schema_version"] == "global_view_v1"
        assert planner.requests[0].planning_context["most_critical_group"]["group"]["candidate_group_id"] == "PG_AUTO_0"
        assert planner.requests[0].snapshot_summary["source"] == "feature_provider_planning_context"
        assert planner.requests[0].feature_snapshot is not None
    finally:
        fixture.cleanup()


def test_measure_fn_override_remains_compatible_and_skips_provider_factory() -> None:
    fixture = RuntimeFixture()
    try:
        provider_factory = RecordingMeasurementProviderFactory()
        calls = 0

        def measure_fn(**kwargs: Any) -> CurrentMeasurement:
            nonlocal calls
            calls += 1
            return _measurement(kwargs["checkpoint_identity"], calls=calls)

        result = run_optimizer_loop(
            fixture.context(
                planner=NullPlanner(),
                measurement_provider_factory=provider_factory,
            ),
            measure_fn=measure_fn,
        )

        assert result.stop_reason == "planner_no_action"
        assert calls == 1
        assert provider_factory.instances == []
    finally:
        fixture.cleanup()


def test_runtime_loop_passes_non_default_diagnostics_policy_to_provider() -> None:
    fixture = RuntimeFixture()
    try:
        provider_factory = RecordingMeasurementProviderFactory()
        policy = RunDiagnosticsPolicy.debug()

        result = run_optimizer_loop(
            fixture.context(
                planner=NullPlanner(),
                measurement_provider_factory=provider_factory,
                diagnostics_policy=policy,
            )
        )

        assert result.stop_reason == "planner_no_action"
        assert provider_factory.instances[0].init_kwargs["diagnostics_policy"] is policy
    finally:
        fixture.cleanup()


def test_previous_attempts_reach_provider_and_next_planner_request() -> None:
    fixture = RuntimeFixture()
    try:
        provider_factory = RecordingMeasurementProviderFactory()
        planner = RecordingScriptedPlanner(
            [PlannedAction("physopt.runtime", rationale="reject")]
        )

        result = run_optimizer_loop(
            fixture.context(
                planner=planner,
                measurement_provider_factory=provider_factory,
                max_iterations=2,
            ),
            promotion_gate_fn=_promotion_gate_with_previous_attempt(),
        )

        assert result.rejected_count == 1
        assert len(provider_factory.instances) == 2
        assert provider_factory.instances[0].current_measurement_calls == [()]
        assert provider_factory.instances[1].current_measurement_calls[0]
        assert len(planner.requests) == 2
        assert planner.requests[1].previous_attempts
        assert planner.requests[1].planning_context is not None
    finally:
        fixture.cleanup()


class RuntimeFixture:
    def __init__(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        self.input_dcp = WORK / "input.dcp"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.output_dcp = WORK / "official_output.dcp"
        base_config = load_config(None, benchmark_id="unit_loop_provider")
        self.config = replace(
            base_config,
            paths=replace(
                base_config.paths,
                scratch_root=WORK / "scratch",
                artifact_root=WORK / "artifacts",
                log_root=WORK / "logs",
            ),
        )

    def context(
        self,
        *,
        planner: Any,
        measurement_provider_factory: Any,
        max_iterations: int = 1,
        diagnostics_policy: Any | None = None,
    ) -> RunContext:
        return RunContext.from_config(
            identity=RunIdentity(
                run_id="unit-provider-run",
                benchmark_id="unit_loop_provider",
                scenario_id="provider_fake",
            ),
            config=self.config,
            input_dcp=self.input_dcp,
            official_output=self.output_dcp,
            max_iterations=max_iterations,
            vivado_session=FakeVivado(),
            rw_worker=FakeRwWorker(),
            action_registry=build_default_action_registry(),
            planner=planner,
            measurement_provider_factory=measurement_provider_factory,
            diagnostics_policy=diagnostics_policy,
        )

    def cleanup(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)


class RecordingMeasurementProviderFactory:
    def __init__(self) -> None:
        self.instances: list[RecordingMeasurementProvider] = []

    def __call__(self, **kwargs: Any) -> "RecordingMeasurementProvider":
        provider = RecordingMeasurementProvider(**kwargs)
        self.instances.append(provider)
        return provider


class RecordingMeasurementProvider:
    def __init__(self, **kwargs: Any) -> None:
        self.init_kwargs = kwargs
        self.vivado_session = kwargs["vivado_session"]
        self.rw_worker = kwargs["rw_worker"]
        self.checkpoint_identity = kwargs["checkpoint_identity"]
        self.current_measurement_calls: list[tuple[dict[str, Any], ...]] = []
        self.feature_provider = RecordingFeatureProvider()

    def get_current_measurement(self, *, previous_attempts: Any = ()) -> CurrentMeasurement:
        self.current_measurement_calls.append(tuple(dict(attempt) for attempt in previous_attempts))
        return _measurement(
            self.checkpoint_identity,
            calls=len(self.current_measurement_calls),
            previous_attempts=previous_attempts,
        )

    def get_feature_provider(self) -> "RecordingFeatureProvider":
        return self.feature_provider


class RecordingFeatureProvider:
    def __init__(self) -> None:
        self.planning_context_calls = 0

    def get_planning_context(self, request: Any) -> Any:
        self.planning_context_calls += 1
        return _PlanningContextView(
            {
                "schema_version": "planning_context_view_v1",
                "global_features": {
                    "schema_version": "global_view_v1",
                    "baseline_timing": {"wns_ns": -0.1},
                },
                "group_index": {
                    "schema_version": "path_group_index_view_v1",
                    "current_most_critical_group_id": "PG_AUTO_0",
                    "candidate_path_groups": [
                        {"candidate_group_id": "PG_AUTO_0"},
                    ],
                },
                "most_critical_group": {
                    "schema_version": "group_feature_view_v1",
                    "group": {"candidate_group_id": "PG_AUTO_0"},
                },
                "overlap_summary": {
                    "reference_group_id": "PG_AUTO_0",
                    "relationships": [],
                },
            }
        )


class _PlanningContextView:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def to_dict(self) -> dict[str, Any]:
        return dict(self.payload)


class RecordingPlanner:
    def __init__(self) -> None:
        self.requests: list[PlanningRequest] = []

    def choose(self, request: PlanningRequest):
        self.requests.append(request)
        return NullPlanner().choose(request)


class RecordingScriptedPlanner(ScriptedPlanner):
    def __init__(self, actions: list[PlannedAction]) -> None:
        super().__init__(actions)
        self.requests: list[PlanningRequest] = []

    def choose(self, request: PlanningRequest):
        self.requests.append(request)
        return super().choose(request)


def _measurement(
    checkpoint_identity: Any,
    *,
    calls: int,
    previous_attempts: Any = (),
) -> CurrentMeasurement:
    metrics = ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=10.0,
        wns_ns=float(calls),
        fmax_mhz=100.0 + float(calls),
        path_group="clk_fpl26contest",
    )
    fast_gate = FastGateResult(
        route_ok=True,
        hold_pulse=HoldPulseResult(
            hold_ok=True,
            pulse_width_ok=True,
            hold_wns_ns=0.1,
            pulse_width_violations=0,
        ),
        raw_line="fake",
    )
    snapshot = evidence_feature_snapshot_object()
    if previous_attempts:
        global_context = dict(snapshot.global_context)
        global_context["previous_attempts"] = [dict(attempt) for attempt in previous_attempts]
        snapshot = replace(snapshot, global_context=global_context)
    return CurrentMeasurement(
        checkpoint_identity=checkpoint_identity,
        benchmark_id="unit_loop_provider",
        contest_clock="clk_fpl26contest",
        metrics=metrics,
        critical_paths=(),
        fast_gate=fast_gate,
        feature_snapshot=snapshot,
        worker_features={},
    )


def _promotion_gate_with_previous_attempt():
    base = _promotion_gate(promoted=False)

    def promote(**kwargs: Any):
        result = base(**kwargs)
        attempt = {
            "schema_version": "previous_attempt_record_v1",
            "iteration": kwargs["request"].iteration,
            "target_candidate_group_ids": ["PG_AUTO_0"],
            "action": kwargs["request"].action_id,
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
        return replace(
            result,
            candidate_result=replace(
                result.candidate_result,
                previous_attempt_record=attempt,
            ),
        )

    return promote

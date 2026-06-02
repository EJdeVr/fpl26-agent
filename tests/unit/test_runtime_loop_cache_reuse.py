from __future__ import annotations

import re
import shutil
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fpl26_agent.actions import (
    ActionExecutionResult,
    ActionRegistry,
    ActionSpec,
    ActionToolContract,
    PreparedAction,
    build_default_action_registry,
)
from fpl26_agent.config import load_config, repo_root
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.planning import PlannedAction, PlanningRequest, ScriptedPlanner
from fpl26_agent.runtime.context import RunContext, RunIdentity
from fpl26_agent.runtime.loop import run_optimizer_loop
from fpl26_agent.runtime.measurement_provider import MeasurementProvider
from fpl26_agent.types import EquivalenceMode
from tests.unit.test_measurement_provider import _feature_result
from tests.unit.test_runtime_loop_fake import FakeRwWorker, FakeVivado, _promotion_gate


WORK = repo_root() / "tests" / "unit" / "_tmp_runtime_loop_cache_reuse"


def test_rejected_attempt_updates_overlay_without_design_recompute() -> None:
    fixture = RuntimeFixture()
    try:
        provider_factory = CacheReuseMeasurementProviderFactory()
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
        assert provider_factory.compute_calls == 1
        assert provider_factory.extraction_previous_attempt_inputs == [()]
        assert len(planner.requests) == 2
        second_request = planner.requests[1]
        assert second_request.previous_attempts == (_previous_attempt(1),)
        assert second_request.planning_context is not None
        assert second_request.planning_context["previous_attempts"] == [
            _previous_attempt(1)
        ]
        assert second_request.feature_snapshot["global_context"]["previous_attempts"] == []
        cache_accesses = provider_factory.providers[0].get_feature_provider().get_cache_accesses()
        assert any(
            access.key.stage == "global_features" and access.hit
            for access in cache_accesses
        )
    finally:
        fixture.cleanup()


def test_no_design_change_attempt_does_not_remeasure_or_recompute() -> None:
    fixture = RuntimeFixture()
    try:
        provider_factory = CacheReuseMeasurementProviderFactory()

        result = run_optimizer_loop(
            fixture.context(
                planner=ScriptedPlanner(
                    [PlannedAction("test.no_mutation", rationale="no-op")]
                ),
                measurement_provider_factory=provider_factory,
                action_registry=_no_mutation_registry(),
            )
        )

        assert result.rejected_count == 1
        assert result.candidate_records[0]["rejection_reason"] == "no_design_change"
        assert provider_factory.compute_calls == 1
        assert len(provider_factory.providers) == 1
    finally:
        fixture.cleanup()


def test_promoted_attempt_advances_design_state_and_misses_old_cache_entry() -> None:
    fixture = RuntimeFixture()
    try:
        provider_factory = CacheReuseMeasurementProviderFactory()
        planner = RecordingScriptedPlanner(
            [PlannedAction("physopt.runtime", rationale="promote")]
        )

        result = run_optimizer_loop(
            fixture.context(
                planner=planner,
                measurement_provider_factory=provider_factory,
                max_iterations=2,
            ),
            promotion_gate_fn=_promotion_gate(promoted=True),
        )

        assert result.promoted_count == 1
        assert provider_factory.compute_calls == 2
        assert len(planner.requests) == 2
        assert planner.requests[1].previous_attempts == ()
        first_accesses = provider_factory.providers[0].get_feature_provider().get_cache_accesses()
        second_accesses = provider_factory.providers[1].get_feature_provider().get_cache_accesses()
        assert first_accesses[0].hit is False
        assert second_accesses[0].hit is False
        assert (
            first_accesses[0].key.design_state.generation_id
            != second_accesses[0].key.design_state.generation_id
        )
    finally:
        fixture.cleanup()


class RuntimeFixture:
    def __init__(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        self.input_dcp = WORK / "input.dcp"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.output_dcp = WORK / "official_output.dcp"
        base_config = load_config(None, benchmark_id="unit_loop_cache_reuse")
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
        action_registry: Any | None = None,
    ) -> RunContext:
        return RunContext.from_config(
            identity=RunIdentity(
                run_id="unit-cache-reuse-run",
                benchmark_id="unit_loop_cache_reuse",
                scenario_id="cache_reuse",
            ),
            config=self.config,
            input_dcp=self.input_dcp,
            official_output=self.output_dcp,
            max_iterations=max_iterations,
            vivado_session=MeasurementVivado(),
            rw_worker=FakeRwWorker(),
            action_registry=action_registry or build_default_action_registry(),
            planner=planner,
            measurement_provider_factory=measurement_provider_factory,
        )

    def cleanup(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)


class CacheReuseMeasurementProviderFactory:
    def __init__(self) -> None:
        self.compute_calls = 0
        self.extraction_previous_attempt_inputs: list[tuple[dict[str, Any], ...]] = []
        self.providers: list[MeasurementProvider] = []

    def __call__(self, **kwargs: Any) -> MeasurementProvider:
        provider = MeasurementProvider(
            **kwargs,
            extraction_fn=self._extract,
        )
        self.providers.append(provider)
        return provider

    def _extract(self, **kwargs: Any) -> Any:
        self.compute_calls += 1
        self.extraction_previous_attempt_inputs.append(
            tuple(dict(attempt) for attempt in kwargs["previous_attempts"])
        )
        return _feature_result(f"design_{self.compute_calls}")


class MeasurementVivado(FakeVivado):
    def __init__(self) -> None:
        super().__init__()
        self.fast_gate_calls = 0

    def run_fast_gate(self) -> FastGateResult:
        self.fast_gate_calls += 1
        return FastGateResult(
            route_ok=True,
            hold_pulse=HoldPulseResult(
                hold_ok=True,
                pulse_width_ok=True,
                hold_wns_ns=0.1,
                pulse_width_violations=0,
            ),
            raw_line="fake",
        )

    def run_tcl(self, script: str, *, operation: str = "vivado_tcl") -> Any:
        match = re.search(r"set fpl26_hold_candidate_group_id \{([^}]*)\}", script)
        group_id = match.group(1) if match else "PG_AUTO_0"
        return SimpleNamespace(
            stdout=(
                "FPL26_GROUP_HOLD_RISK schema_version=1 status=ok "
                "query_mode=finalized_generated_group_predicate "
                f"candidate_group_id={group_id} hold_slack_min_ns=0.080000"
            )
        )


class RecordingScriptedPlanner(ScriptedPlanner):
    def __init__(self, actions: list[PlannedAction]) -> None:
        super().__init__(actions)
        self.requests: list[PlanningRequest] = []

    def choose(self, request: PlanningRequest):
        self.requests.append(request)
        return super().choose(request)


class NoMutationAction:
    def __init__(self) -> None:
        self._spec = ActionSpec(
            action_id="test.no_mutation",
            name="No Mutation",
            description="Unit-test action that returns no design mutation.",
            params_schema={"type": "object", "additionalProperties": False},
            tool_contract=ActionToolContract(
                requires_vivado=True,
                requires_rapidwright=False,
                mutates_vivado=True,
                mutates_rapidwright=False,
                candidate_source="vivado",
            ),
            equivalence_mode=EquivalenceMode.RECIPE_CERTIFICATE,
            tags=("test",),
            executable=True,
        )

    @property
    def spec(self) -> ActionSpec:
        return self._spec

    @property
    def tool_contract(self) -> ActionToolContract:
        return self._spec.tool_contract

    def prepare(
        self,
        *,
        params: Any | None = None,
        rationale: str | None = None,
        source: str | None = None,
    ) -> PreparedAction:
        return PreparedAction(
            spec=self._spec,
            action_id=self._spec.action_id,
            params={},
            attempt_key="test.no_mutation:{}",
            rationale=rationale,
            metadata={"source": source or "test"},
        )

    def execute(self, request: Any) -> ActionExecutionResult:
        return ActionExecutionResult(
            action_id=self._spec.action_id,
            attempt_key=request.prepared.attempt_key,
            mutated=False,
            candidate_path=None,
            candidate_source="vivado",
            action_params={},
            failure_reason="no_design_change",
        )


def _no_mutation_registry() -> ActionRegistry:
    action = NoMutationAction()
    return ActionRegistry([action.spec], actions=[action])


def _promotion_gate_with_previous_attempt():
    base = _promotion_gate(promoted=False)

    def promote(**kwargs: Any):
        result = base(**kwargs)
        return replace(
            result,
            candidate_result=replace(
                result.candidate_result,
                previous_attempt_record=_previous_attempt(kwargs["request"].iteration),
            ),
        )

    return promote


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

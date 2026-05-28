from __future__ import annotations

from types import SimpleNamespace
import unittest

from fpl26_agent.actions import build_default_action_registry
from fpl26_agent.config import load_config, repo_root
from fpl26_agent.features.extraction import FeatureEvidenceExtractionConfig
from fpl26_agent.runtime.loop import MEASURE_ONLY
from tools.benchmark.manifest import FEATURE_EXTRACTION_SCENARIO
from tools.benchmark.manifest import ScenarioSpec
from tools.benchmark.runtime_bridge import (
    classify_control_loop_safety,
    choose_compatibility_planner_decision,
    relax_policy_for_forced_scenario,
    runtime_planner_for_scenario,
    scenario_iterations,
)


class BenchmarkRuntimeBridgeTests(unittest.TestCase):
    def test_runtime_loop_scripted_scenario_builds_scripted_planner(self) -> None:
        planner = runtime_planner_for_scenario(
            ScenarioSpec(
                id="physopt",
                runtime="loop",
                planner="scripted",
                action_id="physopt.runtime",
            )
        )

        self.assertEqual(planner.__class__.__name__, "ScriptedPlanner")

    def test_compatibility_mode_is_explicit(self) -> None:
        decision, action_filter, trace = choose_compatibility_planner_decision(
            ScenarioSpec(
                id="compat",
                runtime="compat",
                planner="scripted",
                actions=(
                    {
                        "action_id": "physopt.runtime",
                        "params": {},
                        "rationale": "test",
                        "source": "scripted",
                    },
                ),
            ),
            benchmark_id="bench",
            action_registry=build_default_action_registry(),
        )

        self.assertEqual(decision.kind, "action")
        self.assertEqual(action_filter, "physopt.runtime")
        self.assertEqual(trace[0]["compatibility_mode"], "runtime_adapter_action_filter")

    def test_feature_extraction_scenario_uses_null_measure_only_loop(self) -> None:
        scenario = ScenarioSpec(
            id=FEATURE_EXTRACTION_SCENARIO,
            runtime="loop",
            planner="null",
            max_iterations=0,
        )

        self.assertEqual(scenario_iterations(None, scenario), 0)
        self.assertEqual(runtime_planner_for_scenario(scenario).__class__.__name__, "NullPlanner")

    def test_measure_only_scenario_allows_zero_candidates(self) -> None:
        classification = classify_control_loop_safety(
            scenario=FEATURE_EXTRACTION_SCENARIO,
            action_id=None,
            result=SimpleNamespace(promoted_count=0, stop_reason=MEASURE_ONLY),
            input_before_sha256="abc",
            input_after_sha256="abc",
            final_official_sha256="abc",
            candidate_records=[],
            provenance_records=[],
            movement_proof_records=[],
            equivalence_records=[],
            artifacts={
                "candidate_artifact_paths": [],
                "movement_proof_artifact_paths": [],
                "regression_log_exists": False,
                "surviving_scratch_paths": [],
            },
            event_counts={
                "rw_detour_move_apply_calls": [],
                "rw_detour_move_plan_calls": [],
                "rw_detour_move_apply_call_count": 0,
                "rw_detour_move_plan_call_count": 0,
                "vivado_open_checkpoint_count": 1,
                "rw_reload_count": 1,
                "candidate_scratch_open_paths": [],
                "vivado_route_repair_call_count": 0,
            },
        )

        self.assertEqual(classification.status, "succeeded")
        self.assertEqual(classification.failures, ())

    def test_unsupported_planner_fails_before_tool_mutation(self) -> None:
        with self.assertRaisesRegex(ValueError, "supports planner"):
            runtime_planner_for_scenario(
                ScenarioSpec(id="bad", runtime="loop", planner="current-policy")
            )

    def test_relaxed_forced_policy_keeps_valid_feature_thresholds(self) -> None:
        config = load_config(repo_root() / "configs" / "default.yaml")

        relaxed = relax_policy_for_forced_scenario(config)
        feature_config = FeatureEvidenceExtractionConfig.from_runtime_config(
            feature_extraction=relaxed.feature_extraction,
            thresholds=relaxed.policy,
        )

        self.assertEqual(relaxed.policy.detour_ratio_min, 1.0)
        self.assertEqual(feature_config.evidence_flags.detour_ratio_min, 1.0)


if __name__ == "__main__":
    unittest.main()

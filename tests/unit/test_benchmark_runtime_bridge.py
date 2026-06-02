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
    choose_planner_decision,
    relax_policy_for_forced_scenario,
    runtime_planner_for_scenario,
    scenario_iterations,
)
from tools.benchmark.boundary_controller import (
    build_planner_boundary_get_all_features_artifact,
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

    def test_planner_decision_selects_scripted_action_for_runtime_loop(self) -> None:
        decision, action_filter, trace = choose_planner_decision(
            ScenarioSpec(
                id="loop",
                runtime="loop",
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
        self.assertEqual(trace[0]["runtime_mode"], "runtime_loop")
        self.assertEqual(trace[0]["selected_action_id"], "physopt.runtime")

    def test_feature_extraction_scenario_uses_null_measure_only_loop(self) -> None:
        scenario = ScenarioSpec(
            id=FEATURE_EXTRACTION_SCENARIO,
            runtime="loop",
            planner="null",
            max_iterations=0,
        )

        self.assertEqual(scenario_iterations(None, scenario), 0)
        self.assertEqual(runtime_planner_for_scenario(scenario).__class__.__name__, "NullPlanner")

    def test_boundary_planner_uses_provider_group_for_most_critical_physopt(self) -> None:
        scenario = ScenarioSpec(
            id="physopt_runtime_most_critical",
            runtime="loop",
            planner="boundary",
            controller="planner_boundary",
            action_id="physopt.runtime",
            requests=(
                {"kind": "list_path_groups"},
                {
                    "kind": "propose_physopt",
                    "action_id": "physopt.runtime",
                    "target": {"mode": "most_critical_group"},
                },
            ),
            max_iterations=1,
        )
        planner = runtime_planner_for_scenario(
            scenario,
            action_registry=build_default_action_registry(),
        )

        decision = planner.choose(
            SimpleNamespace(
                iteration_index=1,
                benchmark_id="bench",
                scenario_id=scenario.id,
                feature_provider=_FakeBoundaryFeatureProvider(),
            )
        )

        self.assertEqual(decision.kind, "action")
        self.assertEqual(decision.action.action_id, "physopt.runtime")
        self.assertEqual(
            decision.action.params["target_path_group_ids"],
            ["PG_AUTO_0"],
        )
        self.assertEqual(decision.action.source, "planner_boundary")
        trace = decision.raw_response["boundary_request_trace"]
        self.assertEqual(trace[-1]["validation_source"], "ActionGateway/ActionRegistry")
        self.assertEqual(trace[-1]["group_id_source"], "FeatureProvider")

    def test_boundary_planner_rejects_unknown_explicit_group(self) -> None:
        scenario = ScenarioSpec(
            id="physopt_groups",
            runtime="loop",
            planner="boundary",
            controller="planner_boundary",
            action_id="physopt.runtime",
            requests=(
                {
                    "kind": "propose_physopt",
                    "action_id": "physopt.runtime",
                    "target": {
                        "mode": "groups",
                        "group_ids": ["PG_AUTO_UNKNOWN"],
                    },
                },
            ),
            max_iterations=1,
        )
        planner = runtime_planner_for_scenario(
            scenario,
            action_registry=build_default_action_registry(),
        )

        decision = planner.choose(
            SimpleNamespace(
                iteration_index=1,
                feature_provider=_FakeBoundaryFeatureProvider(),
            )
        )

        self.assertEqual(decision.kind, "invalid")
        self.assertIn("unknown candidate group", decision.reason)

    def test_planner_boundary_get_all_features_artifact_captures_methods(self) -> None:
        artifact = build_planner_boundary_get_all_features_artifact(
            _FakeBoundaryFeatureProvider()
        )

        self.assertEqual(
            artifact["schema_version"],
            "planner_boundary_get_all_features_v2",
        )
        responses = artifact["responses"]
        self.assertEqual(
            responses["get_global_features"]["response"]["payload"][
                "implementation_state"
            ],
            "fully_placed_and_routed",
        )
        self.assertEqual(
            responses["get_group_features"][0]["group_id"],
            "PG_AUTO_0",
        )
        self.assertEqual(
            responses["get_runtime_scope"]["request"]["group_ids"],
            ["PG_AUTO_0"],
        )
        self.assertEqual(
            responses["get_route_pressure_features"]["full_design"]["status"],
            "skipped",
        )
        self.assertEqual(
            responses["get_route_pressure_features"]["by_group"][0]["response"][
                "payload"
            ]["scope"],
            "path_group_region",
        )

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

    def test_measure_only_scenario_allows_seed_pool_fallback_restart(self) -> None:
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
                "vivado_open_checkpoint_count": 2,
                "feature_seed_pool_fallback_restart_count": 1,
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


class _FakeBoundaryFeatureProvider:
    def get_global_features(self):
        return {
            "implementation_state": "fully_placed_and_routed",
            "clocking": {
                "target_clock": "clk_fpl26contest",
                "clock_period_ns": 4.0,
                "single_clock_domain_only": True,
            },
            "timing": {
                "setup": {
                    "wns_ns": -0.1,
                    "tns_ns": -1.0,
                    "num_failing_endpoints": 1,
                },
                "hold": {
                    "whs_ns": 0.02,
                    "ths_ns": 0.0,
                    "num_failing_endpoints": 0,
                },
            },
            "design_size": {
                "cell_count": 120,
                "net_count": 180,
                "used": {
                    "lut": 45,
                    "ff": 60,
                    "bram": 8,
                    "dsp": 12,
                    "uram": 0,
                },
                "utilization_fraction": {
                    "lut": 0.8459,
                    "ff": 0.5639,
                    "bram": 0.5714,
                    "dsp": 0.5455,
                    "uram": None,
                },
            },
        }

    def get_route_pressure_features(
        self,
        *,
        group_id=None,
        expansion_tiles=20,
        window_size_tiles=None,
        max_regions=None,
    ):
        return {
            "scope": "full_routed_dcp" if group_id is None else "path_group_region",
            "group_id": group_id,
            "expansion_tiles": expansion_tiles,
        }

    def get_group_index(self):
        return {
            "candidate_path_groups": [
                {
                    "candidate_group_id": "PG_AUTO_0",
                    "generated_path_group_name": "pg_auto_provider",
                }
            ],
            "current_most_critical_group_id": "PG_AUTO_0",
        }

    def get_group_features(self, group_id):
        return {
            "candidate_group_id": group_id,
            "summary": {"source": "fake_provider"},
        }

    def get_most_critical_group_features(self):
        return self.get_group_features("PG_AUTO_0")

    def get_overlap_summary(self):
        return {"pair_count": 0}

    def get_overlap_features(self, left_group_id, right_group_id):
        return {"left_group_id": left_group_id, "right_group_id": right_group_id}

    def get_runtime_scope(self, group_ids):
        return {"group_ids": list(group_ids)}

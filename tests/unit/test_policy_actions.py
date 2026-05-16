from __future__ import annotations

import unittest

from fpl26_agent.config import load_config
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.policy.action_catalog import (
    P4_VALIDATION_NOOP,
    ActionCatalogEntry,
    ImplementationStatus,
    build_action_catalog,
    entry_by_id,
)
from fpl26_agent.policy.action_ranker import rank_actions, select_best_action
from fpl26_agent.policy.rules import (
    CLOCKOPT_BLOCKED_UNTIL_P10,
    FEATURE_NOT_RELEVANT,
    IMPLEMENTATION_NOT_AVAILABLE,
    P4_SCAFFOLD_RESERVED,
    PHASE_NOT_AVAILABLE,
    PLACEHOLDER_ALREADY_FAILED,
    admit_actions,
)
from fpl26_agent.types import ActionId, DesignScale, EquivalenceMode, FeatureSnapshot, Pathology


class PolicyActionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config()

    def test_catalog_contains_p4_scaffold_noop_with_equivalence_declaration(self) -> None:
        catalog = build_action_catalog()
        entry = entry_by_id(catalog, P4_VALIDATION_NOOP)

        self.assertTrue(entry.scaffold_only)
        self.assertEqual(entry.implementation_status, ImplementationStatus.P4_SCAFFOLD)
        self.assertEqual(entry.required_equivalence_mode, EquivalenceMode.EXACT_LOGICAL_HASH)
        self.assertEqual(entry.implementation_phase, 4)

    def test_catalog_keeps_p5_plus_actions_non_executable_in_p4(self) -> None:
        admissions = admit_actions(
            snapshot=_snapshot(pathology_guess=Pathology.ROUTING_DOMINATED),
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=4,
        )
        by_id = {admission.action_id: admission for admission in admissions}

        self.assertTrue(by_id[P4_VALIDATION_NOOP].executable)
        for action in ActionId:
            with self.subTest(action=action.value):
                self.assertFalse(by_id[action.value].executable)
                self.assertIsNotNone(by_id[action.value].block_reason)

    def test_catalog_admits_all_p5_recipe_actions_in_p5(self) -> None:
        admissions = admit_actions(
            snapshot=_snapshot(
                pathology_guess=Pathology.ROUTING_DOMINATED,
                net_delay_fraction_top20_mean=0.95,
                max_detour_ratio=4.0,
                shared_net_count_top20=20,
                max_shared_net_path_count=12,
                hold_margin_min_ns=0.2,
            ),
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=5,
        )
        by_id = {admission.action_id: admission for admission in admissions}

        for action in {
            ActionId.PHYSOPT_RUNTIME,
            ActionId.PHYSOPT_EXPLORE,
            ActionId.REROUTE_HOT_BRANCH,
            ActionId.REROUTE_SHARED_SUBPATH,
        }:
            with self.subTest(action=action.value):
                self.assertTrue(by_id[action.value].executable)
                self.assertIsNone(by_id[action.value].block_reason)
                self.assertEqual(
                    by_id[action.value].entry.implementation_status,
                    ImplementationStatus.IMPLEMENTED,
                )

        for action in {
            ActionId.REPLICATE_CLUSTERED_SMALL,
            ActionId.MOVE_DETOUR_GUIDED,
            ActionId.CLOCKOPT_ONCE,
        }:
            with self.subTest(action=action.value):
                self.assertFalse(by_id[action.value].executable)

    def test_real_recipe_status_is_distinct_from_p4_scaffold(self) -> None:
        entry = ActionCatalogEntry(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            params={"physopt_mode": "scoped_routing_opt"},
            estimated_runtime_sec=180,
            estimated_risk="low",
            required_equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            implementation_phase=5,
            implementation_status=ImplementationStatus.IMPLEMENTED,
            preset_ref=ActionId.PHYSOPT_RUNTIME.value,
            scaffold_only=False,
        )

        admission = admit_actions(
            snapshot=_snapshot(
                pathology_guess=Pathology.ROUTING_DOMINATED,
                net_delay_fraction_top20_mean=0.95,
            ),
            thresholds=self.config.policy,
            catalog=(entry,),
            current_phase=5,
        )[0]

        self.assertTrue(admission.executable)
        self.assertEqual(admission.status, "admitted")

    def test_p5_implemented_actions_are_feature_gated(self) -> None:
        admissions = admit_actions(
            snapshot=_snapshot(
                net_delay_fraction_top20_mean=0.2,
                max_detour_ratio=1.0,
                shared_net_count_top20=0,
                hold_margin_min_ns=0.2,
            ),
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=5,
        )
        by_id = {admission.action_id: admission for admission in admissions}

        self.assertFalse(by_id[ActionId.PHYSOPT_RUNTIME.value].executable)
        self.assertTrue(
            by_id[ActionId.PHYSOPT_RUNTIME.value].block_reason.startswith(
                f"{FEATURE_NOT_RELEVANT}:routing_below_threshold"
            )
        )
        self.assertFalse(by_id[ActionId.REROUTE_HOT_BRANCH.value].executable)
        self.assertTrue(
            by_id[ActionId.REROUTE_HOT_BRANCH.value].block_reason.startswith(
                f"{FEATURE_NOT_RELEVANT}:detour_below_threshold"
            )
        )

    def test_reroute_actions_require_strong_hold_margin_for_admission(self) -> None:
        admissions = admit_actions(
            snapshot=_snapshot(
                max_detour_ratio=4.0,
                shared_net_count_top20=20,
                hold_margin_min_ns=0.01,
            ),
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=5,
        )
        by_id = {admission.action_id: admission for admission in admissions}

        self.assertFalse(by_id[ActionId.REROUTE_HOT_BRANCH.value].executable)
        self.assertTrue(
            by_id[ActionId.REROUTE_HOT_BRANCH.value].block_reason.startswith(
                f"{FEATURE_NOT_RELEVANT}:hold_margin_below_threshold"
            )
        )

    def test_real_actions_cannot_be_made_executable_with_p4_scaffold_status(self) -> None:
        entry = ActionCatalogEntry(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            params={"physopt_mode": "scoped_routing_opt"},
            estimated_runtime_sec=180,
            estimated_risk="low",
            required_equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            implementation_phase=5,
            implementation_status=ImplementationStatus.P4_SCAFFOLD,
            preset_ref=ActionId.PHYSOPT_RUNTIME.value,
            scaffold_only=False,
        )

        admission = admit_actions(
            snapshot=_snapshot(
                pathology_guess=Pathology.ROUTING_DOMINATED,
                net_delay_fraction_top20_mean=0.95,
            ),
            thresholds=self.config.policy,
            catalog=(entry,),
            current_phase=5,
        )[0]

        self.assertFalse(admission.executable)
        self.assertEqual(admission.block_reason, P4_SCAFFOLD_RESERVED)

    def test_clockopt_once_is_blocked_before_p10_even_if_enum_exists(self) -> None:
        admissions = admit_actions(
            snapshot=_snapshot(pathology_guess=Pathology.CLOCK_SENSITIVE, wns=-0.01),
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=4,
        )
        clockopt = {admission.action_id: admission for admission in admissions}[
            ActionId.CLOCKOPT_ONCE.value
        ]

        self.assertFalse(clockopt.executable)
        self.assertEqual(clockopt.block_reason, CLOCKOPT_BLOCKED_UNTIL_P10)
        self.assertEqual(clockopt.feature_reason, "clock_sensitive")

    def test_p10_actions_remain_unimplemented_even_when_feature_relevant(self) -> None:
        admissions = admit_actions(
            snapshot=_snapshot(
                pathology_guess=Pathology.SHARED_FANOUT,
                shared_net_count_top20=24,
                fanout_cluster_score_max=0.90,
                fanout_cluster_score=0.80,
                fanout_hot_net_count=4,
            ),
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=10,
        )
        future_action = {admission.action_id: admission for admission in admissions}[
            ActionId.BLOCKREG_DSP.value
        ]

        self.assertFalse(future_action.executable)
        self.assertEqual(future_action.block_reason, IMPLEMENTATION_NOT_AVAILABLE)

    def test_p7_detour_actions_are_exact_hash_and_feature_gated_after_seam7(self) -> None:
        admissions = admit_actions(
            snapshot=_snapshot(
                pathology_guess=Pathology.DETOUR_DOMINATED,
                max_detour_ratio=4.0,
                mean_detour_ratio_top10=3.0,
                hold_margin_min_ns=0.02,
                hard_block_crossing_score=0.0,
                clock_region_span_mean=1.0,
            ),
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=7,
        )
        by_id = {admission.action_id: admission for admission in admissions}

        for action in {
            ActionId.MOVE_DETOUR_GUIDED.value,
            ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
        }:
            with self.subTest(action=action):
                self.assertTrue(by_id[action].executable)
                self.assertIsNone(by_id[action].block_reason)
                self.assertEqual(by_id[action].feature_reason, "detour_move")
                self.assertEqual(
                    by_id[action].entry.required_equivalence_mode,
                    EquivalenceMode.EXACT_LOGICAL_HASH,
                )
                self.assertEqual(
                    by_id[action].entry.implementation_status,
                    ImplementationStatus.IMPLEMENTED,
                )

        below_threshold = admit_actions(
            snapshot=_snapshot(
                pathology_guess=Pathology.DETOUR_DOMINATED,
                max_detour_ratio=1.0,
                mean_detour_ratio_top10=1.0,
                hold_margin_min_ns=0.02,
                hard_block_crossing_score=0.0,
                clock_region_span_mean=1.0,
            ),
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=7,
        )
        blocked = {admission.action_id: admission for admission in below_threshold}
        for action in {
            ActionId.MOVE_DETOUR_GUIDED.value,
            ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
        }:
            with self.subTest(action=f"{action}:below_threshold"):
                self.assertFalse(blocked[action].executable)
                self.assertTrue(
                    blocked[action].block_reason.startswith(
                        f"{FEATURE_NOT_RELEVANT}:detour_move_below_threshold"
                    )
                )

    def test_p7_detour_policy_uses_action_preset_detour_thresholds(self) -> None:
        admissions = admit_actions(
            snapshot=_snapshot(
                pathology_guess=Pathology.DETOUR_DOMINATED,
                max_detour_ratio=1.6,
                mean_detour_ratio_top10=1.3,
                hold_margin_min_ns=0.02,
                hard_block_crossing_score=0.0,
                clock_region_span_mean=1.0,
            ),
            thresholds=self.config.policy,
            catalog=_p7_detour_catalog(),
            current_phase=7,
        )

        by_id = {admission.action_id: admission for admission in admissions}
        for action in {
            ActionId.MOVE_DETOUR_GUIDED.value,
            ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
        }:
            with self.subTest(action=action):
                self.assertTrue(by_id[action].executable)
                self.assertEqual(by_id[action].feature_reason, "detour_move")

    def test_p7_detour_policy_blocks_missing_or_broad_risk_evidence(self) -> None:
        base = {
            "pathology_guess": Pathology.DETOUR_DOMINATED,
            "max_detour_ratio": 3.0,
            "mean_detour_ratio_top10": 1.8,
            "hold_margin_min_ns": 0.02,
            "critical_region_clb_site_headroom": 0.35,
            "route_fragility_score": 0.25,
            "hard_block_crossing_score": 0.0,
            "clock_region_span_mean": 1.0,
        }
        cases = (
            (
                {"hold_margin_min_ns": None},
                "detour_move_hold_margin_unavailable",
            ),
            (
                {"hold_margin_min_ns": -0.001},
                "detour_move_hold_margin_below_threshold",
            ),
            (
                {"critical_region_clb_site_headroom": 0.0},
                "detour_move_clb_headroom_unavailable",
            ),
            (
                {"route_fragility_score": 0.0},
                "detour_move_route_fragility_unavailable",
            ),
            (
                {"hard_block_crossing_score": 0.01},
                "detour_move_hard_block_crossing_risk",
            ),
            (
                {"clock_region_span_mean": 5.0},
                "detour_move_clock_region_span_risk",
            ),
        )

        for overrides, expected_reason in cases:
            with self.subTest(expected_reason=expected_reason):
                snapshot = _snapshot(**{**base, **overrides})
                admissions = admit_actions(
                    snapshot=snapshot,
                    thresholds=self.config.policy,
                    catalog=_p7_detour_catalog(),
                    current_phase=7,
                )
                for admission in admissions:
                    self.assertFalse(admission.executable)
                    self.assertEqual(admission.feature_reason, expected_reason)
                    self.assertEqual(
                        admission.block_reason,
                        f"{FEATURE_NOT_RELEVANT}:{expected_reason}",
                    )

    def test_all_non_p6_future_actions_remain_blocked_at_phase6(self) -> None:
        admissions = admit_actions(
            snapshot=_snapshot(
                pathology_guess=Pathology.BLOCK_ENDPOINT,
                max_detour_ratio=4.0,
                mean_detour_ratio_top10=3.0,
                path_spread_tiles_mean=250.0,
                block_endpoint_mix={"dsp": 0.8, "bram": 0.7, "uram": 0.6},
                wns=-0.01,
                hold_margin_min_ns=0.2,
            ),
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=6,
        )
        by_id = {admission.action_id: admission for admission in admissions}
        expected_block_reasons = {
            ActionId.MOVE_DETOUR_GUIDED.value: f"{PHASE_NOT_AVAILABLE}:P7",
            ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value: f"{PHASE_NOT_AVAILABLE}:P7",
            ActionId.BLOCKREG_DSP.value: f"{PHASE_NOT_AVAILABLE}:P10",
            ActionId.BLOCKREG_BRAM.value: f"{PHASE_NOT_AVAILABLE}:P10",
            ActionId.BLOCKREG_URAM.value: f"{PHASE_NOT_AVAILABLE}:P10",
            ActionId.PBLOCK_LOCAL_REPACK.value: f"{PHASE_NOT_AVAILABLE}:P10",
            ActionId.TIGHTEN_CLOCK_BOOTSTRAP.value: f"{PHASE_NOT_AVAILABLE}:P10",
            ActionId.CLOCKOPT_ONCE.value: CLOCKOPT_BLOCKED_UNTIL_P10,
        }

        for action, expected_reason in expected_block_reasons.items():
            with self.subTest(action=action):
                self.assertFalse(by_id[action].executable)
                self.assertEqual(by_id[action].block_reason, expected_reason)
                self.assertNotIn("feature_not_relevant", by_id[action].block_reason)

    def test_p6_replication_actions_are_executable_when_feature_relevant(self) -> None:
        admissions = admit_actions(
            snapshot=_snapshot(
                pathology_guess=Pathology.SHARED_FANOUT,
                shared_net_count_top20=24,
                max_shared_net_path_count=12,
                fanout_cluster_score_max=0.90,
                fanout_cluster_score=0.80,
                fanout_hot_net_count=4,
                max_hot_net_fanout=256,
            ),
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=6,
        )
        by_id = {admission.action_id: admission for admission in admissions}

        for action in {
            ActionId.REPLICATE_CLUSTERED_SMALL.value,
            ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
        }:
            with self.subTest(action=action):
                self.assertTrue(by_id[action].executable)
                self.assertIsNone(by_id[action].block_reason)
                self.assertEqual(by_id[action].feature_reason, "fanout_cluster")
                self.assertEqual(
                    by_id[action].entry.required_equivalence_mode,
                    EquivalenceMode.RECIPE_CERTIFICATE,
                )
                self.assertEqual(
                    by_id[action].entry.implementation_status,
                    ImplementationStatus.IMPLEMENTED,
                )

    def test_p6_replication_actions_are_feature_gated_when_implemented(self) -> None:
        admissions = admit_actions(
            snapshot=_snapshot(
                fanout_cluster_score_max=0.0,
                fanout_cluster_score=0.0,
                fanout_hot_net_count=0,
                shared_net_count_top20=0,
                max_shared_net_path_count=0,
            ),
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=6,
        )
        replicate = {admission.action_id: admission for admission in admissions}[
            ActionId.REPLICATE_CLUSTERED_SMALL.value
        ]

        self.assertFalse(replicate.executable)
        self.assertTrue(
            replicate.block_reason.startswith(
                f"{FEATURE_NOT_RELEVANT}:fanout_cluster_below_threshold"
            )
        )

    def test_replication_relevance_can_come_from_shared_or_hot_fanout(self) -> None:
        for overrides, expected_reason in (
            (
                {
                    "fanout_cluster_score_max": 0.0,
                    "fanout_cluster_score": 0.0,
                    "fanout_hot_net_count": 24,
                    "shared_net_count_top20": 0,
                },
                "hot_fanout",
            ),
            (
                {
                    "fanout_cluster_score_max": 0.0,
                    "fanout_cluster_score": 0.0,
                    "fanout_hot_net_count": 0,
                    "shared_net_count_top20": 24,
                    "max_shared_net_path_count": 3,
                },
                "shared_fanout",
            ),
        ):
            with self.subTest(expected_reason=expected_reason):
                admissions = admit_actions(
                    snapshot=_snapshot(**overrides),
                    thresholds=self.config.policy,
                    catalog=build_action_catalog(),
                    current_phase=6,
                )
                replicate = {admission.action_id: admission for admission in admissions}[
                    ActionId.REPLICATE_CLUSTERED_SMALL.value
                ]

                self.assertTrue(replicate.executable)
                self.assertIsNone(replicate.block_reason)
                self.assertEqual(replicate.feature_reason, expected_reason)

    def test_ranker_returns_only_p4_scaffold_as_executable_choice(self) -> None:
        snapshot = _snapshot(pathology_guess=Pathology.DETOUR_DOMINATED, max_detour_ratio=4.0)
        admissions = admit_actions(
            snapshot=snapshot,
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=4,
        )

        ranked = rank_actions(
            admissions=admissions,
            snapshot=snapshot,
            thresholds=self.config.policy,
        )
        best = select_best_action(ranked)

        self.assertEqual([action.action_id for action in ranked], [P4_VALIDATION_NOOP])
        self.assertIsNotNone(best)
        self.assertEqual(best.action_id, P4_VALIDATION_NOOP)

    def test_ranker_is_stable_for_blocked_reasoning_catalog(self) -> None:
        snapshot = _snapshot(
            pathology_guess=Pathology.SHARED_FANOUT,
            shared_net_count_top20=24,
            max_shared_net_path_count=12,
            fanout_cluster_score_max=0.90,
            fanout_cluster_score=0.80,
            fanout_hot_net_count=4,
        )
        admissions = admit_actions(
            snapshot=snapshot,
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=4,
        )

        first = rank_actions(
            admissions=admissions,
            snapshot=snapshot,
            thresholds=self.config.policy,
            include_blocked=True,
        )
        second = rank_actions(
            admissions=admissions,
            snapshot=snapshot,
            thresholds=self.config.policy,
            include_blocked=True,
        )

        self.assertEqual([item.to_dict() for item in first], [item.to_dict() for item in second])
        self.assertIn(
            first[0].action_id,
            {
                ActionId.REROUTE_SHARED_SUBPATH.value,
                ActionId.REPLICATE_CLUSTERED_SMALL.value,
                ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            },
        )
        self.assertFalse(first[0].admission.executable)

    def test_placeholder_history_can_return_no_executable_action_without_p8_stop_rules(self) -> None:
        snapshot = _snapshot()
        admissions = admit_actions(
            snapshot=snapshot,
            thresholds=self.config.policy,
            catalog=build_action_catalog(),
            current_phase=4,
            failed_action_ids={P4_VALIDATION_NOOP},
        )
        ranked = rank_actions(
            admissions=admissions,
            snapshot=snapshot,
            thresholds=self.config.policy,
        )

        noop = {admission.action_id: admission for admission in admissions}[P4_VALIDATION_NOOP]
        self.assertEqual(noop.block_reason, PLACEHOLDER_ALREADY_FAILED)
        self.assertEqual(ranked, ())
        self.assertIsNone(select_best_action(ranked))

    def test_p7_detour_ranking_distinguishes_local_and_fence_aware_moves(self) -> None:
        local_snapshot = _snapshot(
            pathology_guess=Pathology.DETOUR_DOMINATED,
            max_detour_ratio=3.0,
            mean_detour_ratio_top10=1.8,
            path_spread_tiles_mean=20.0,
            critical_region_clb_site_headroom=0.6,
            hold_margin_min_ns=0.1,
            route_fragility_score=0.2,
            hard_block_crossing_score=0.0,
            clock_region_span_mean=1.0,
        )
        local_ranked = rank_actions(
            admissions=admit_actions(
                snapshot=local_snapshot,
                thresholds=self.config.policy,
                catalog=_p7_detour_catalog(),
                current_phase=7,
            ),
            snapshot=local_snapshot,
            thresholds=self.config.policy,
        )

        spread_snapshot = _snapshot(
            pathology_guess=Pathology.DETOUR_DOMINATED,
            max_detour_ratio=3.0,
            mean_detour_ratio_top10=1.8,
            path_spread_tiles_mean=300.0,
            critical_region_clb_site_headroom=0.1,
            hold_margin_min_ns=0.01,
            route_fragility_score=0.8,
            hard_block_crossing_score=0.0,
            clock_region_span_mean=1.0,
        )
        spread_ranked = rank_actions(
            admissions=admit_actions(
                snapshot=spread_snapshot,
                thresholds=self.config.policy,
                catalog=_p7_detour_catalog(),
                current_phase=7,
            ),
            snapshot=spread_snapshot,
            thresholds=self.config.policy,
        )

        self.assertEqual(
            local_ranked[0].action_id,
            ActionId.MOVE_DETOUR_GUIDED.value,
        )
        self.assertEqual(
            spread_ranked[0].action_id,
            ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
        )


def _snapshot(**overrides) -> FeatureSnapshot:
    values = {
        "benchmark_id": "fixture",
        "design_scale": DesignScale.SMALL,
        "lut_count": 100,
        "ff_count": 200,
        "dsp_count": 1,
        "bram_count": 2,
        "uram_count": 0,
        "contest": ContestClockMetrics(
            clock_name="clk_fpl26contest",
            period_ns=4.0,
            wns_ns=overrides.pop("wns", -0.25),
            fmax_mhz=235.294118,
            path_group="clk_fpl26contest",
        ),
        "net_delay_fraction_top20_mean": 0.7,
        "logic_delay_fraction_top20_mean": 0.3,
        "shared_net_count_top20": 4,
        "shared_cell_count_top20": 2,
        "max_shared_net_path_count": 3,
        "max_shared_cell_path_count": 2,
        "max_detour_ratio": 2.1,
        "mean_detour_ratio_top10": 1.4,
        "path_spread_tiles_mean": 30.0,
        "path_spread_tiles_max": 70.0,
        "critical_region_clb_site_headroom": 0.35,
        "fanout_hot_net_count": 3,
        "max_hot_net_fanout": 180,
        "fanout_cluster_score": 0.8,
        "fanout_cluster_score_max": 0.9,
        "congestion_score": 0.2,
        "clock_region_span_mean": 1.5,
        "hard_block_crossing_score": 0.1,
        "block_endpoint_mix": {"dsp": 0.0, "bram": 0.0, "uram": 0.0},
        "hold_margin_min_ns": None,
        "route_fragility_score": 0.25,
        "pathology_guess": Pathology.MIXED,
        "pathology_confidence": 0.9,
    }
    values.update(overrides)
    return FeatureSnapshot(**values)


def _p7_detour_catalog() -> tuple[ActionCatalogEntry, ...]:
    return tuple(
        entry
        for entry in build_action_catalog()
        if entry.action_id
        in {
            ActionId.MOVE_DETOUR_GUIDED.value,
            ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
        }
    )


if __name__ == "__main__":
    unittest.main()

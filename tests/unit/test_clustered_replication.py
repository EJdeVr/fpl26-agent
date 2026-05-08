from __future__ import annotations

import unittest

from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.recipes.clustered_replication import (
    CLUSTERED_REPLICATION_PLANNER_ALGORITHM,
    EMPTY_REPLICATION_TIMING_EVIDENCE,
    FF_DRIVER_FANOUT_REPLICATION,
    PLAN_OVER_CAP,
    SOURCE_CHECKPOINT_IDENTITY_REQUIRED,
    SUPPORTED_REPLICATION_TYPES,
    ClusteredReplicationPlan,
    build_clustered_replication_plan_request,
    clustered_replication_plan_digest,
    clustered_replication_scope_digest,
    normalize_clustered_replication_params,
)
from fpl26_agent.types import ActionId


class ClusteredReplicationPlanningTests(unittest.TestCase):
    def test_normalized_params_are_deterministic_explicit_cap_profiles(self) -> None:
        small = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
            params={
                **_base_params(),
                "allowed_replication_types": list(reversed(SUPPORTED_REPLICATION_TYPES)),
            },
        )
        medium = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            params=_medium_params(),
        )

        self.assertEqual(small.allowed_replication_types, SUPPORTED_REPLICATION_TYPES)
        self.assertEqual(medium.allowed_replication_types, SUPPORTED_REPLICATION_TYPES)
        self.assertEqual(small.planner_algorithm, CLUSTERED_REPLICATION_PLANNER_ALGORITHM)
        self.assertEqual(medium.planner_algorithm, CLUSTERED_REPLICATION_PLANNER_ALGORITHM)
        self.assertEqual(small.cluster_policy, medium.cluster_policy)
        self.assertEqual(small.repair_mode, medium.repair_mode)
        self.assertLessEqual(small.max_replicas, medium.max_replicas)
        self.assertLessEqual(small.max_sink_groups, medium.max_sink_groups)

    def test_param_normalization_clamps_profile_hard_caps(self) -> None:
        params = {
            **_base_params(),
            "max_candidate_objects": 999,
            "max_paths_scanned": 999,
            "max_candidate_sinks": 999,
            "max_sink_groups": 999,
            "max_replicas": 999,
            "max_cone_cells": 999,
            "max_cone_depth": 999,
            "max_changed_cells": 999,
            "max_changed_nets": 999,
            "placement_search_radius_tiles": 999,
            "timeout_sec": 999,
        }

        small = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
            params=params,
        )
        medium = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            params=params,
        )

        self.assertEqual(small.max_replicas, 1)
        self.assertEqual(small.max_sink_groups, 2)
        self.assertEqual(small.timeout_sec, 240)
        self.assertEqual(medium.max_replicas, 4)
        self.assertEqual(medium.max_sink_groups, 5)
        self.assertEqual(medium.timeout_sec, 420)
        self.assertIn("max_replicas_capped", small.cap_reason_tags())
        self.assertIn("timeout_sec_capped", medium.cap_reason_tags())

    def test_invalid_params_fail_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported_replication_type"):
            normalize_clustered_replication_params(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params={**_base_params(), "allowed_replication_types": ["unknown"]},
            )
        with self.assertRaisesRegex(ValueError, "unsupported_replication_param"):
            normalize_clustered_replication_params(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params={**_base_params(), "hidden_knob": 1},
            )
        with self.assertRaisesRegex(ValueError, "invalid_replication_limit"):
            normalize_clustered_replication_params(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params={**_base_params(), "max_replicas": 0},
            )

    def test_plan_request_requires_source_identity_and_fresh_paths(self) -> None:
        request = build_clustered_replication_plan_request(
            action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
            params=_base_params(),
            preset_ref=ActionId.REPLICATE_CLUSTERED_SMALL.value,
            critical_paths=(
                _path(index=2, slack=-0.1, net="late"),
                _path(index=1, slack=-0.4, net="worst"),
            ),
            source_checkpoint_identity=_identity(),
            snapshot={"fanout_cluster_score_max": 0.9},
        )

        self.assertEqual(request["planner_algorithm"], CLUSTERED_REPLICATION_PLANNER_ALGORITHM)
        self.assertEqual(request["source_checkpoint_identity"]["byte_count"], 12)
        self.assertEqual(
            [item["path_index"] for item in request["contest_critical_paths"]],
            [1, 2],
        )
        self.assertEqual(request["feature_snapshot"]["fanout_cluster_score_max"], 0.9)

        with self.assertRaisesRegex(ValueError, SOURCE_CHECKPOINT_IDENTITY_REQUIRED):
            build_clustered_replication_plan_request(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params=_base_params(),
                preset_ref=None,
                critical_paths=(_path(index=1, slack=-0.1, net="n1"),),
                source_checkpoint_identity=None,
            )
        with self.assertRaisesRegex(ValueError, EMPTY_REPLICATION_TIMING_EVIDENCE):
            build_clustered_replication_plan_request(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params=_base_params(),
                preset_ref=None,
                critical_paths=(),
                source_checkpoint_identity=_identity(),
            )

    def test_plan_and_scope_digests_are_stable_and_scope_relevant(self) -> None:
        plan = _plan()
        equivalent = _plan(
            selected_object={
                "source_net": "hot_net",
                "logical_name": "u_src_reg",
                "source_object_kind": "ff",
                "driver_pin": "u_src_reg/Q",
            }
        )
        changed_identity = _plan(
            source_checkpoint_identity={
                "path": "other.dcp",
                "byte_count": 12,
                "sha256": "a" * 64,
            }
        )
        changed_partition = _plan(
            partition_evidence={
                "original_sink_pins": ["a/D", "b/D"],
                "sink_partition": {"original": ["b/D"], "replica_0": ["a/D"]},
            }
        )

        self.assertEqual(clustered_replication_plan_digest(plan), equivalent.plan_digest())
        self.assertEqual(clustered_replication_scope_digest(plan), equivalent.scope_digest())
        self.assertNotEqual(plan.scope_digest(), changed_identity.scope_digest())
        self.assertNotEqual(plan.scope_digest(), changed_partition.scope_digest())
        self.assertTrue(plan.plan_digest().startswith("replication-plan-sha256:"))
        self.assertTrue(plan.scope_digest().startswith("replication-scope-sha256:"))

        scope = plan.scope_data()
        self.assertEqual(scope["selected_object"]["logical_name"], "u_src_reg")
        self.assertEqual(scope["replication_type"], FF_DRIVER_FANOUT_REPLICATION)
        self.assertEqual(scope["partition_evidence"]["sink_partition"]["replica_0"], ["b/D"])
        self.assertEqual(scope["source_checkpoint_identity"]["sha256"], "a" * 64)

    def test_plan_enforces_selected_values_within_caps(self) -> None:
        with self.assertRaisesRegex(ValueError, PLAN_OVER_CAP):
            _plan(selected_replica_count=2)


def _base_params() -> dict:
    return {
        "allowed_replication_types": list(SUPPORTED_REPLICATION_TYPES),
        "max_candidate_objects": 12,
        "max_paths_scanned": 12,
        "max_candidate_sinks": 48,
        "max_sink_groups": 2,
        "max_replicas": 1,
        "max_cone_cells": 4,
        "max_cone_depth": 2,
        "max_changed_cells": 6,
        "max_changed_nets": 8,
        "placement_search_radius_tiles": 12,
        "cluster_policy": "timing_region_balanced_v1",
        "only_use_empty_sites": True,
        "repair_mode": "targeted_nets_delay",
        "timeout_sec": 180,
    }


def _medium_params() -> dict:
    return {
        **_base_params(),
        "max_candidate_objects": 24,
        "max_paths_scanned": 24,
        "max_candidate_sinks": 96,
        "max_sink_groups": 5,
        "max_replicas": 4,
        "max_cone_cells": 12,
        "max_cone_depth": 4,
        "max_changed_cells": 18,
        "max_changed_nets": 24,
        "placement_search_radius_tiles": 30,
        "timeout_sec": 300,
    }


def _plan(**overrides) -> ClusteredReplicationPlan:
    normalized = normalize_clustered_replication_params(
        action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
        params=_base_params(),
    )
    values = {
        "action_id": ActionId.REPLICATE_CLUSTERED_SMALL.value,
        "preset_ref": ActionId.REPLICATE_CLUSTERED_SMALL.value,
        "normalized_params": normalized,
        "source_checkpoint_identity": _identity(),
        "selected_object": {
            "source_object_kind": "ff",
            "logical_name": "u_src_reg",
            "source_net": "hot_net",
            "driver_pin": "u_src_reg/Q",
        },
        "replication_type": FF_DRIVER_FANOUT_REPLICATION,
        "sink_clusters": (
            {
                "cluster_id": "original",
                "sink_pins": ["a/D"],
                "region": "clock_region_X0Y0",
            },
            {
                "cluster_id": "replica_0",
                "sink_pins": ["b/D"],
                "region": "clock_region_X1Y0",
            },
        ),
        "selected_replica_count": 1,
        "placement_targets": (
            {
                "replica_id": "replica_0",
                "site": "SLICE_X10Y20",
                "bel": "AFF",
            },
        ),
        "partition_evidence": {
            "original_sink_pins": ["a/D", "b/D"],
            "sink_partition": {"original": ["a/D"], "replica_0": ["b/D"]},
        },
        "reason_tags": ("fanout_cluster", "sink_separability"),
    }
    values.update(overrides)
    return ClusteredReplicationPlan(**values)


def _identity() -> dict:
    return {"path": "working_best.dcp", "byte_count": 12, "sha256": "a" * 64}


def _path(*, index: int, slack: float, net: str) -> ContestCriticalPath:
    return ContestCriticalPath(
        path_index=index,
        slack_ns=slack,
        requirement_ns=4.0,
        datapath_delay_ns=4.0 - slack,
        net_delay_ns=2.5,
        logic_delay_ns=1.5,
        logic_levels=3,
        group="clk_fpl26contest",
        startpoint_pin="src/C",
        endpoint_pin="dst/D",
        pins=("src/Q", "dst/D"),
        cells=("src", "dst"),
        nets=(net,),
        net_source_pins=("src/Q",),
        net_sink_pins=("dst/D",),
    )


if __name__ == "__main__":
    unittest.main()

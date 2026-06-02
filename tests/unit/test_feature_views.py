from __future__ import annotations

import sys
import unittest
from copy import deepcopy
from unittest import mock


class FeatureViewModuleTests(unittest.TestCase):
    def test_global_view_import_does_not_import_llm_matrix(self) -> None:
        sys.modules.pop("fpl26_agent.features.llm_matrix", None)

        from fpl26_agent.features.views.global_view import build_global_feature_view

        self.assertTrue(callable(build_global_feature_view))
        self.assertNotIn("fpl26_agent.features.llm_matrix", sys.modules)

    def test_global_view_matches_compatibility_wrapper_for_snapshot_object(self) -> None:
        from fpl26_agent.features.llm_matrix import build_llm_global_context
        from fpl26_agent.features.views.global_view import build_global_feature_view
        from tests.evidence_fixtures import evidence_feature_snapshot_object

        snapshot = evidence_feature_snapshot_object()

        self.assertEqual(
            build_global_feature_view(snapshot),
            build_llm_global_context(snapshot),
        )

    def test_global_view_matches_compatibility_wrapper_for_raw_context(self) -> None:
        from fpl26_agent.features.llm_matrix import build_llm_global_context
        from fpl26_agent.features.views.global_view import build_global_feature_view
        from tests.evidence_fixtures import global_context

        context = global_context()

        self.assertEqual(
            build_global_feature_view(context, benchmark_id="fixture"),
            build_llm_global_context(context, benchmark_id="fixture"),
        )

    def test_global_view_projects_slim_planner_context_with_design_size(self) -> None:
        from fpl26_agent.features.views.global_view import build_global_feature_view
        from tests.evidence_fixtures import global_context

        view = build_global_feature_view(
            global_context(),
            design_size={
                "schema_version": "rapidwright_design_size_features_v2",
                "checkpoint_identity": {
                    "path": "design.dcp",
                    "byte_count": 10,
                    "sha256": "abc",
                },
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
        )

        self.assertEqual(
            set(view),
            {"implementation_state", "clocking", "timing", "design_size"},
        )
        self.assertEqual(view["implementation_state"], "fully_placed_and_routed")
        self.assertEqual(view["clocking"]["target_clock"], "clk_fpl26contest")
        self.assertEqual(view["timing"]["setup"]["num_failing_endpoints"], 1)
        self.assertEqual(view["design_size"]["cell_count"], 120)
        self.assertNotIn("schema_version", view)
        self.assertNotIn("critical_sample_distribution", view)

    def test_path_group_index_import_does_not_import_llm_matrix(self) -> None:
        sys.modules.pop("fpl26_agent.features.llm_matrix", None)

        from fpl26_agent.features.views.path_group_index_view import (
            build_path_group_index_view,
        )

        self.assertTrue(callable(build_path_group_index_view))
        self.assertNotIn("fpl26_agent.features.llm_matrix", sys.modules)

    def test_path_group_index_is_compact_and_deterministic(self) -> None:
        from fpl26_agent.features.views.path_group_index_view import (
            PATH_GROUP_INDEX_VIEW_SCHEMA_VERSION,
            build_path_group_index_view,
        )
        from tests.evidence_fixtures import candidate_path_group_snapshot

        snapshot = candidate_path_group_snapshot()

        left = build_path_group_index_view(snapshot)
        right = build_path_group_index_view(deepcopy(snapshot))

        self.assertEqual(left, right)
        self.assertEqual(left["schema_version"], PATH_GROUP_INDEX_VIEW_SCHEMA_VERSION)
        self.assertEqual(left["iteration"], 0)
        self.assertEqual(left["status"], "ok")
        self.assertEqual(left["target_clock"], "clk_fpl26contest")
        self.assertEqual(left["current_most_critical_group_id"], "PG_AUTO_0")
        self.assertEqual(
            left["path_group_creation"],
            {
                "source": "setup_seed_path_group_creation",
                "status": "ok",
                "requested_group_count": 5,
                "generated_group_count": 1,
                "max_group_width": 512,
                "seed_pool_size": 500,
                "seed_pool_nworst": 500,
                "failing_seed_count": 1,
            },
        )

        group = left["candidate_path_groups"][0]
        self.assertEqual(group["candidate_group_id"], "PG_AUTO_0")
        self.assertEqual(group["generated_vivado_path_group_name"], "PG_AUTO_0")
        self.assertEqual(group["criticality_rank"], 1)
        self.assertEqual(group["group_kind"], "critical_path_branch_cluster")
        self.assertTrue(group["contains_current_absolute_worst_path"])
        self.assertEqual(group["seed_rank"], 1)
        self.assertEqual(group["seed_slack"], -0.1)
        self.assertEqual(group["covered_seed_count"], 1)
        self.assertEqual(group["group_width"], 1)
        self.assertEqual(group["max_group_width"], 512)
        self.assertEqual(group["match_anchor_kind"], "pip")
        self.assertEqual(group["emit_through_object_kind"], "net")
        self.assertFalse(group["no_through_fallback"])
        self.assertFalse(group["object_fallback_evidence"])

        forbidden_fields = {
            "covered_seed_paths",
            "ordered_pins",
            "ordered_cells",
            "ordered_nets",
            "route_branch_observations",
            "route_branches",
            "selector",
            "representative_paths",
            "generated_tcl",
            "vivado_path_groups",
            "rapidwright_mapping_report",
            "rapidwright_enrichment_report",
        }
        self.assertFalse(forbidden_fields & set(group))

    def test_path_group_index_accepts_full_snapshot_object(self) -> None:
        from fpl26_agent.features.views.path_group_index_view import (
            build_path_group_index_view,
        )
        from tests.evidence_fixtures import evidence_feature_snapshot_object

        view = build_path_group_index_view(evidence_feature_snapshot_object())

        self.assertEqual(
            view["candidate_path_groups"][0]["candidate_group_id"],
            "PG_AUTO_0",
        )

    def test_path_group_index_rank_falls_back_to_list_order(self) -> None:
        from fpl26_agent.features.views.path_group_index_view import (
            build_path_group_index_view,
        )
        from tests.evidence_fixtures import candidate_group, candidate_path_group_snapshot

        first = candidate_group(candidate_group_id="PG_AUTO_0", current_rank=None)
        second = candidate_group(
            candidate_group_id="PG_AUTO_1",
            generated_vivado_path_group_name="PG_AUTO_1",
            current_rank=3,
        )
        snapshot = candidate_path_group_snapshot(
            candidate_path_groups=[first, second],
            current_most_critical_group_id="PG_AUTO_0",
        )

        groups = build_path_group_index_view(snapshot)["candidate_path_groups"]

        self.assertEqual(groups[0]["criticality_rank"], 1)
        self.assertEqual(groups[1]["criticality_rank"], 3)

    def test_most_critical_group_view_returns_current_group(self) -> None:
        from fpl26_agent.features.views.path_group_index_view import (
            build_most_critical_path_group_view,
            build_path_group_index_view,
        )
        from tests.evidence_fixtures import candidate_path_group_snapshot

        snapshot = candidate_path_group_snapshot()

        most_critical = build_most_critical_path_group_view(snapshot)
        index_group = build_path_group_index_view(snapshot)["candidate_path_groups"][0]

        self.assertEqual(most_critical["current_most_critical_group_id"], "PG_AUTO_0")
        self.assertEqual(most_critical["group"], index_group)

    def test_most_critical_group_view_allows_empty_zero_seed_snapshot(self) -> None:
        from fpl26_agent.features.views.path_group_index_view import (
            build_most_critical_path_group_view,
        )
        from tests.evidence_fixtures import candidate_path_group_snapshot

        snapshot = candidate_path_group_snapshot(
            status="no_failing_seed_paths",
            current_most_critical_group_id=None,
            candidate_path_groups=[],
            path_group_creation={
                "source": "setup_seed_path_group_creation",
                "status": "no_failing_seed_paths",
                "requested_group_count": 5,
                "generated_group_count": 0,
                "max_group_width": 512,
                "seed_pool_size": 500,
                "seed_pool_nworst": 500,
                "failing_seed_count": 0,
            },
        )

        view = build_most_critical_path_group_view(snapshot)

        self.assertIsNone(view["current_most_critical_group_id"])
        self.assertIsNone(view["group"])

    def test_most_critical_group_view_rejects_stale_group_id(self) -> None:
        from fpl26_agent.features.views.common import FeatureViewProjectionError
        from fpl26_agent.features.views.path_group_index_view import (
            build_most_critical_path_group_view,
        )
        from tests.evidence_fixtures import candidate_path_group_snapshot

        snapshot = candidate_path_group_snapshot(
            current_most_critical_group_id="PG_AUTO_STALE"
        )

        with self.assertRaisesRegex(FeatureViewProjectionError, "does not match"):
            build_most_critical_path_group_view(snapshot)

    def test_group_view_import_does_not_import_llm_matrix(self) -> None:
        sys.modules.pop("fpl26_agent.features.llm_matrix", None)

        from fpl26_agent.features.views.group_view import build_group_feature_view

        self.assertTrue(callable(build_group_feature_view))
        self.assertNotIn("fpl26_agent.features.llm_matrix", sys.modules)

    def test_group_view_returns_compact_target_schema(self) -> None:
        from fpl26_agent.features.views.group_view import build_group_feature_view
        from tests.evidence_fixtures import (
            candidate_path_group_snapshot,
            evidence_feature_snapshot_object,
        )

        snapshot = candidate_path_group_snapshot()

        view = build_group_feature_view(snapshot, "PG_AUTO_0")
        self.assertEqual(
            list(view),
            [
                "candidate_group_id",
                "worst_path",
                "worst_path_geometry",
                "worst_path_routing",
                "group",
                "group_timing",
                "group_geometry",
                "group_routing",
            ],
        )
        self.assertEqual(
            build_group_feature_view(evidence_feature_snapshot_object(), "PG_AUTO_0"),
            view,
        )
        self.assertEqual(
            view,
            {
                "candidate_group_id": "PG_AUTO_0",
                "worst_path": {
                    "seed_path_id": "seed_path_0001",
                    "slack_ns": -0.1,
                    "requirement_ns": 4.0,
                    "datapath_delay_ns": 4.1,
                    "net_delay_ns": 3.4,
                    "logic_delay_ns": 0.7,
                    "net_delay_percent": 82.9,
                    "logic_delay_percent": 17.1,
                    "logic_levels": 4,
                    "setup_clock_skew_ns": 0.0,
                    "hold_slack_min_ns": 0.08,
                },
                "worst_path_geometry": {
                    "launch_data_pin_xy": [10.0, 20.0],
                    "capture_data_pin_centroid_xy": [14.0, 25.0],
                    "interior_logic_centroid_xy": [12.0, 22.0],
                    "endpoint_midpoint_xy": [12.0, 22.5],
                    "source_to_capture_centroid_distance_tiles": 9.0,
                    "capture_data_pin_spread_tiles": 0.0,
                    "logic_placement_balance": {
                        "along_launch_to_capture_fraction": 0.5,
                        "perpendicular_offset_tiles": 0.5,
                        "source_side_cell_fraction": 0.5,
                        "sink_side_cell_fraction": 0.5,
                    },
                },
                "worst_path_routing": {
                    "route_pip_count": 3,
                    "route_tile_count": 2,
                    "routed_length_tiles": 4,
                    "detour_ratio": 1.25,
                    "max_branch_fanout": 1,
                },
                "group": {
                    "covered_seed_count": 1,
                    "from_count": 1,
                    "to_count": 1,
                    "group_width": 1,
                },
                "group_timing": {
                    "path_count": 1,
                    "failing_path_count": 1,
                    "worst_slack_ns": -0.1,
                    "median_slack_ns": -0.1,
                    "tns_ns": -0.1,
                    "net_delay_percent": 82.9,
                    "logic_delay_percent": 17.1,
                    "logic_levels": 4,
                    "setup_clock_skew_ns": 0.0,
                    "hold_slack_min_ns": 0.08,
                },
                "group_geometry": {
                    "launch_data_pin_xy": [9.0, 19.0],
                    "capture_data_pin_centroid_xy": [15.0, 26.0],
                    "interior_logic_centroid_xy": [11.0, 21.0],
                    "endpoint_midpoint_xy": [12.0, 22.5],
                    "source_to_capture_centroid_distance_tiles": 10.0,
                    "capture_data_pin_spread_tiles": 2.0,
                    "capture_endpoint_pin_count": 2,
                    "cell_bbox_tiles": {
                        "min_x": 8,
                        "min_y": 18,
                        "max_x": 16,
                        "max_y": 27,
                    },
                    "logic_placement_balance": {
                        "along_launch_to_capture_fraction": 0.4,
                        "perpendicular_offset_tiles": 1.0,
                        "source_side_cell_fraction": 0.25,
                        "sink_side_cell_fraction": 0.75,
                    },
                    "hard_block_endpoint_mix": {
                        "bram": 0.0,
                        "dsp": 0.0,
                        "uram": 0.0,
                        "clb": 1.0,
                    },
                },
                "group_routing": {
                    "branch_count": 2,
                    "route_pip_count": {"total": 10, "median": 5.0, "max": 7},
                    "route_tile_count": {"total": 8, "median": 4.0, "max": 6},
                    "fanout": {"median": 3.0, "max": 4},
                    "detour_ratio": {"median": 1.25, "max": 1.4},
                    "routed_length_tiles": {"median": 6.0, "max": 8},
                },
            },
        )

    def test_group_view_rejects_empty_or_unknown_group_id(self) -> None:
        from fpl26_agent.features.views.common import FeatureViewProjectionError
        from fpl26_agent.features.views.group_view import build_group_feature_view
        from tests.evidence_fixtures import candidate_path_group_snapshot

        snapshot = candidate_path_group_snapshot()

        with self.assertRaisesRegex(FeatureViewProjectionError, "non-empty string"):
            build_group_feature_view(snapshot, "")
        with self.assertRaisesRegex(FeatureViewProjectionError, "not emitted"):
            build_group_feature_view(snapshot, "PG_AUTO_MISSING")

    def test_group_view_selects_seed_id_and_computes_group_timing(self) -> None:
        from fpl26_agent.features.views.group_view import build_group_feature_view
        from tests.evidence_fixtures import candidate_group, candidate_path_group_snapshot

        base = candidate_group()
        older_path = deepcopy(base["covered_seed_paths"][0])
        older_path.update(
            {
                "path_id": "seed_path_0000",
                "path_rank": 1,
                "slack_ns": -0.3,
                "net_delay_percent": 70.0,
                "logic_delay_percent": 30.0,
                "logic_levels": 8,
                "setup_clock_skew_ns": -0.04,
            }
        )
        selected_path = deepcopy(base["covered_seed_paths"][0])
        selected_path.update(
            {
                "path_id": "seed_path_0002",
                "path_rank": 2,
                "slack_ns": -0.2,
                "net_delay_percent": 90.0,
                "logic_delay_percent": 10.0,
                "logic_levels": 2,
                "setup_clock_skew_ns": 0.02,
            }
        )
        group = candidate_group(
            seed_path_id="seed_path_0002",
            covered_seed_count=2,
            covered_seed_path_ids=["seed_path_0000", "seed_path_0002"],
            covered_seed_paths=[older_path, selected_path],
        )
        snapshot = candidate_path_group_snapshot(candidate_path_groups=[group])

        view = build_group_feature_view(snapshot, "PG_AUTO_0")

        self.assertEqual(view["worst_path"]["seed_path_id"], "seed_path_0002")
        self.assertEqual(view["worst_path"]["slack_ns"], -0.2)
        self.assertEqual(
            view["group_timing"],
            {
                "path_count": 2,
                "failing_path_count": 2,
                "worst_slack_ns": -0.3,
                "median_slack_ns": -0.25,
                "tns_ns": -0.5,
                "net_delay_percent": 80.0,
                "logic_delay_percent": 20.0,
                "logic_levels": 5.0,
                "setup_clock_skew_ns": -0.01,
                "hold_slack_min_ns": 0.08,
            },
        )

        fallback_group = candidate_group(
            seed_path_id="seed_path_missing",
            covered_seed_count=2,
            covered_seed_path_ids=["seed_path_0000", "seed_path_0002"],
            covered_seed_paths=[selected_path, older_path],
        )
        fallback = build_group_feature_view(
            candidate_path_group_snapshot(candidate_path_groups=[fallback_group]),
            "PG_AUTO_0",
        )
        self.assertEqual(fallback["worst_path"]["seed_path_id"], "seed_path_0000")

    def test_group_view_excludes_raw_debug_fields(self) -> None:
        from fpl26_agent.features.views.group_view import build_group_feature_view
        from tests.evidence_fixtures import candidate_group, candidate_path_group_snapshot

        group = candidate_group(
            selector={"validation": {"truncated_by_cap": False}},
        )
        snapshot = candidate_path_group_snapshot(candidate_path_groups=[group])

        view = build_group_feature_view(snapshot, "PG_AUTO_0")

        forbidden_keys = {
            "covered_seed_paths",
            "ordered_pins",
            "ordered_cells",
            "ordered_nets",
            "route_branch_observations",
            "selector",
            "net",
            "source_pin",
            "sink_pin",
            "relationship_reasons",
            "shared_nets",
            "derived_evidence_flags",
            "diagnostics",
            "rapidwright_mapping_report",
            "rapidwright_enrichment_report",
            "source",
            "path_group",
            "schema_version",
            "iteration",
            "criticality_rank",
            "route_branches",
            "route_branches_partial",
            "congestion_and_pressure_overlap",
        }
        self.assertFalse(
            _contains_any_key(view, forbidden_keys),
            "group view exposed raw/debug evidence",
        )

    def test_overlap_summary_import_does_not_import_llm_matrix(self) -> None:
        sys.modules.pop("fpl26_agent.features.llm_matrix", None)

        from fpl26_agent.features.views.overlap_view import (
            build_overlap_summary_view,
        )

        self.assertTrue(callable(build_overlap_summary_view))
        self.assertNotIn("fpl26_agent.features.llm_matrix", sys.modules)

    def test_overlap_summary_returns_minimal_routed_overlap_projection(self) -> None:
        from fpl26_agent.features.views.overlap_view import build_overlap_summary_view
        from tests.evidence_fixtures import evidence_feature_snapshot_object

        snapshot = _two_group_snapshot_with_relationship()

        summary = build_overlap_summary_view(snapshot)

        self.assertEqual(
            summary,
            {
                "reference_group_id": "PG_AUTO_0",
                "relationships": [
                    {
                        "candidate_group_id": "PG_AUTO_1",
                        "shared_pip_count": 4,
                        "reference_pip_fraction": 0.25,
                        "candidate_pip_fraction": 0.5,
                        "shared_tile_count": 3,
                    }
                ],
            },
        )
        self.assertFalse(
            _contains_any_key(
                summary,
                {
                    "schema_version",
                    "iteration",
                    "other_criticality_rank",
                    "relationship_reasons",
                    "route_overlap",
                    "shared_emit_through_object_count",
                    "shared_match_anchor_resource_count",
                    "shared_nets",
                    "shared_seed_path_count",
                    "shared_seed_startpoint_count",
                    "shared_seed_endpoint_count",
                    "timing_comparison",
                },
            )
        )
        empty_object_summary = build_overlap_summary_view(evidence_feature_snapshot_object())
        self.assertEqual(
            empty_object_summary["relationships"],
            [],
        )

    def test_overlap_summary_handles_empty_snapshots(self) -> None:
        from fpl26_agent.features.views.overlap_view import build_overlap_summary_view
        from tests.evidence_fixtures import candidate_path_group_snapshot

        snapshot = candidate_path_group_snapshot(
            status="no_failing_seed_paths",
            current_most_critical_group_id=None,
            candidate_path_groups=[],
            cross_group_context={
                "reference_group_id": None,
                "definition": "unit fixture",
                "relationships": [],
            },
        )

        summary = build_overlap_summary_view(snapshot)

        self.assertEqual(summary["relationships"], [])

    def test_pair_overlap_view_returns_represented_pair(self) -> None:
        from fpl26_agent.features.views.overlap_view import build_pair_overlap_view

        snapshot = _two_group_snapshot_with_relationship()

        pair = build_pair_overlap_view(snapshot, "PG_AUTO_0", "PG_AUTO_1")

        self.assertEqual(
            pair,
            {
                "left_group_id": "PG_AUTO_0",
                "right_group_id": "PG_AUTO_1",
                "reference_group_id": "PG_AUTO_0",
                "candidate_group_id": "PG_AUTO_1",
                "shared_pip_count": 4,
                "reference_pip_fraction": 0.25,
                "candidate_pip_fraction": 0.5,
                "shared_tile_count": 3,
            },
        )
        self.assertFalse(
            _contains_any_key(
                pair,
                {
                    "schema_version",
                    "requested_left_group_id",
                    "requested_right_group_id",
                    "evidence_reference_group_id",
                    "evidence_other_candidate_group_id",
                    "relationship_direction",
                    "other_criticality_rank",
                    "relationship",
                    "relationship_reasons",
                    "route_overlap",
                    "shared_nets",
                    "timing_comparison",
                },
            )
        )

    def test_pair_overlap_view_rejects_invalid_or_unavailable_pairs(self) -> None:
        from fpl26_agent.features.views.common import FeatureViewProjectionError
        from fpl26_agent.features.views.overlap_view import build_pair_overlap_view
        from tests.evidence_fixtures import candidate_group

        snapshot = _two_group_snapshot_with_relationship()
        third = candidate_group(
            candidate_group_id="PG_AUTO_2",
            generated_vivado_path_group_name="PG_AUTO_2",
            current_rank=3,
            contains_current_absolute_worst_path=False,
        )
        unavailable_snapshot = deepcopy(snapshot)
        unavailable_snapshot["candidate_path_groups"].append(third)

        with self.assertRaisesRegex(FeatureViewProjectionError, "must differ"):
            build_pair_overlap_view(snapshot, "PG_AUTO_0", "PG_AUTO_0")
        with self.assertRaisesRegex(FeatureViewProjectionError, "unknown"):
            build_pair_overlap_view(snapshot, "PG_AUTO_0", "PG_AUTO_UNKNOWN")
        with self.assertRaisesRegex(FeatureViewProjectionError, "not available"):
            build_pair_overlap_view(unavailable_snapshot, "PG_AUTO_1", "PG_AUTO_2")

    def test_llm_global_context_delegates_to_global_view_builder(self) -> None:
        from fpl26_agent.features import llm_matrix
        from tests.evidence_fixtures import evidence_feature_snapshot_object

        expected = {"schema_version": "test", "benchmark_id": "fixture"}
        with mock.patch.object(
            llm_matrix,
            "build_global_feature_view",
            return_value=expected,
        ) as builder:
            result = llm_matrix.build_llm_global_context(
                evidence_feature_snapshot_object()
            )

        self.assertEqual(result, expected)
        builder.assert_called_once()

    def test_llm_candidate_snapshot_delegates_group_and_overlap_projection(self) -> None:
        from fpl26_agent.features import llm_matrix
        from tests.evidence_fixtures import candidate_path_group_snapshot

        snapshot = candidate_path_group_snapshot()
        expected_group = {
            "candidate_group_id": "PG_AUTO_0",
            "criticality_rank": 1,
            "path_group": {},
            "timing": {},
            "route_branches": [],
            "geometry": {},
            "fanout": {"max_fanout": 0},
            "congestion_and_pressure_overlap": {},
        }
        expected_context = {"relationships": []}

        with mock.patch.object(
            llm_matrix,
            "project_group_feature_entry",
            return_value=expected_group,
        ) as group_projector, mock.patch.object(
            llm_matrix,
            "project_overlap_context_for_matrix",
            return_value=expected_context,
        ) as overlap_projector:
            result = llm_matrix.build_llm_candidate_path_group_snapshot(snapshot)

        self.assertEqual(result["candidate_path_groups"], [expected_group])
        self.assertEqual(result["cross_group_context"], expected_context)
        group_projector.assert_called_once()
        overlap_projector.assert_called_once()

    def test_llm_feature_matrix_builds_current_payload(self) -> None:
        from fpl26_agent.features.llm_matrix import build_llm_feature_matrix
        from tests.evidence_fixtures import evidence_feature_snapshot_object

        snapshot = evidence_feature_snapshot_object()

        final_matrix = build_llm_feature_matrix(snapshot)

        self.assertEqual(
            set(final_matrix),
            {"global_context", "candidate_path_group_snapshot"},
        )

    def test_removed_final_matrix_wrapper_stays_removed(self) -> None:
        from fpl26_agent.features import extraction

        self.assertFalse(hasattr(extraction, "final_feature_matrix_from_snapshot"))


def _two_group_snapshot_with_relationship() -> dict:
    from tests.evidence_fixtures import candidate_group, candidate_path_group_snapshot

    first = candidate_group()
    second = candidate_group(
        candidate_group_id="PG_AUTO_1",
        generated_vivado_path_group_name="PG_AUTO_1",
        current_rank=2,
        contains_current_absolute_worst_path=False,
    )
    return candidate_path_group_snapshot(
        current_most_critical_group_id="PG_AUTO_0",
        candidate_path_groups=[first, second],
        cross_group_context={
            "reference_group_id": "PG_AUTO_0",
            "definition": "unit fixture",
            "relationships": [
                {
                    "other_candidate_group_id": "PG_AUTO_1",
                    "relationship_reasons": ["shared_net"],
                    "shared_seed_path_ids": ["seed_path_0001", "seed_path_0002"],
                    "shared_seed_startpoints": ["top/src_reg/C"],
                    "shared_seed_endpoints": ["top/dst_reg/D"],
                    "shared_emit_through_objects": ["net:top/net0"],
                    "shared_match_anchor_resources": ["INT_X0Y0/PIP_A"],
                    "shared_nets": ["top/raw_net0", "top/raw_net1", "top/raw_net2"],
                    "timing_comparison": {
                        "reference_worst_slack_ns": -0.1,
                        "other_worst_slack_ns": -0.09,
                        "other_tns_ns": -0.09,
                    },
                    "route_overlap": {
                        "shared_route_pip_count": 4,
                        "shared_route_tile_count": 3,
                        "reference_fraction_route_pips_shared": 0.25,
                        "other_fraction_route_pips_shared": 0.5,
                    },
                    "shared_physical_regions": {},
                }
            ],
        },
    )


def _contains_any_key(value: object, keys: set[str]) -> bool:
    if isinstance(value, dict):
        return any(key in keys for key in value) or any(
            _contains_any_key(child, keys) for child in value.values()
        )
    if isinstance(value, list):
        return any(_contains_any_key(child, keys) for child in value)
    return False


if __name__ == "__main__":
    unittest.main()

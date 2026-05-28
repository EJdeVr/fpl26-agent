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
                "source": "failing_seed_path_group_creation",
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
        self.assertEqual(
            group["generated_tcl_resolution"],
            {
                "status": "ok",
                "no_through_fallback": False,
                "from_count": 1,
                "to_count": 1,
                "through_count": 1,
                "through_kind": "net",
                "group_width": 1,
                "max_group_width": 512,
                "duplicate_predicate": False,
            },
        )

        forbidden_fields = {
            "generated_group_path_tcl",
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
        self.assertFalse(forbidden_fields & set(group["generated_tcl_resolution"]))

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
        self.assertNotIn("generated_group_path_tcl", most_critical["group"])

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
                "source": "failing_seed_path_group_creation",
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

    def test_final_feature_matrix_remains_compatible(self) -> None:
        from fpl26_agent.features.extraction import final_feature_matrix_from_snapshot
        from fpl26_agent.features.llm_matrix import build_llm_feature_matrix
        from tests.evidence_fixtures import evidence_feature_snapshot_object

        snapshot = evidence_feature_snapshot_object()

        final_matrix = final_feature_matrix_from_snapshot(snapshot)

        self.assertEqual(final_matrix, build_llm_feature_matrix(snapshot))
        self.assertEqual(
            set(final_matrix),
            {"global_context", "candidate_path_group_snapshot"},
        )


if __name__ == "__main__":
    unittest.main()

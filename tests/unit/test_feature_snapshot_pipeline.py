from __future__ import annotations

import inspect
import unittest

from fpl26_agent.features.llm_matrix import (
    LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
    LLM_GLOBAL_CONTEXT_SCHEMA_VERSION,
    build_llm_candidate_path_group_snapshot,
    build_llm_feature_matrix,
    build_llm_global_context,
)
from fpl26_agent.features import contracts
from fpl26_agent.features.extraction import (
    EvidenceFeatureSnapshot,
    FeatureEvidenceExtractionConfig,
    FeatureEvidenceExtractionError,
    _attach_feature_extraction_limits,
    _validate_evidence_bundle,
    extract_feature_evidence,
    final_feature_matrix_from_snapshot,
)

from tests.evidence_fixtures import (
    candidate_group,
    candidate_path_group_snapshot,
    evidence_feature_snapshot_object,
    global_context,
)


class FeatureSnapshotPipelineTests(unittest.TestCase):
    def test_production_extractor_uses_failing_seed_path_group_pipeline(self) -> None:
        source = inspect.getsource(extract_feature_evidence)

        self.assertIn("export_failing_seed_pool", source)
        self.assertIn("extract_path_group_branches", source)
        self.assertIn("create_path_group_clusters", source)
        self.assertIn("resolve_generated_path_group_tcl", source)
        self.assertNotIn("build_candidate_path_group_snapshot", source)
        self.assertNotIn("validate_candidate_selectors", source)
        self.assertNotIn("validate_vivado_path_groups", source)

    def test_evidence_snapshot_preserves_global_and_candidate_objects(self) -> None:
        snapshot = evidence_feature_snapshot_object()

        payload = snapshot.to_dict()

        self.assertEqual(payload["global_context"]["analysis_scope"]["target_clock"], "clk_fpl26contest")
        self.assertEqual(
            payload["candidate_path_group_snapshot"]["target_clock"],
            "clk_fpl26contest",
        )
        self.assertIn(
            "candidate_path_groups",
            payload["candidate_path_group_snapshot"],
        )

    def test_bundle_validation_rejects_missing_current_group(self) -> None:
        group = candidate_group()
        candidate_snapshot = candidate_path_group_snapshot(
            current_most_critical_group_id="pg_0000000000",
            candidate_path_groups=[group],
        )

        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            "current_most_critical_group_id",
        ):
            _validate_evidence_bundle(_global_context_with_limits(), candidate_snapshot)

    def test_bundle_validation_accepts_zero_failing_seed_snapshot(self) -> None:
        candidate_snapshot = candidate_path_group_snapshot(
            status="no_failing_seed_paths",
            current_most_critical_group_id=None,
            candidate_path_groups=[],
            cross_group_context={
                "reference_group_id": None,
                "definition": "unit fixture",
                "relationships": [],
            },
            path_group_creation={
                "source": "failing_seed_path_group_creation",
                "status": "no_failing_seed_paths",
                "requested_group_count": 5,
                "generated_group_count": 0,
                "max_group_width": 512,
                "seed_pool_size": 500,
                "seed_pool_nworst": 500,
                "failing_seed_count": 0,
                "failing_seed_path_ids": [],
            },
        )

        _validate_evidence_bundle(_global_context_with_limits(), candidate_snapshot)

    def test_bundle_validation_rejects_pg_auto0_without_absolute_worst(self) -> None:
        group = candidate_group()
        group["covered_seed_path_ids"] = ["seed_path_0002"]
        group["covered_seed_paths"][0]["path_id"] = "seed_path_0002"
        group["seed_path_id"] = "seed_path_0002"
        group["contains_current_absolute_worst_path"] = True
        candidate_snapshot = candidate_path_group_snapshot(
            current_most_critical_group_id=group["candidate_group_id"],
            candidate_path_groups=[group],
            path_group_creation={
                "source": "failing_seed_path_group_creation",
                "status": "ok",
                "requested_group_count": 5,
                "generated_group_count": 1,
                "max_group_width": 512,
                "seed_pool_size": 500,
                "seed_pool_nworst": 500,
                "failing_seed_count": 2,
                "failing_seed_path_ids": ["seed_path_0001", "seed_path_0002"],
            },
        )

        with self.assertRaisesRegex(FeatureEvidenceExtractionError, "PG_AUTO_0"):
            _validate_evidence_bundle(_global_context_with_limits(), candidate_snapshot)

    def test_bundle_validation_rejects_non_boolean_derived_flags(self) -> None:
        group = candidate_group()
        group["derived_evidence_flags"]["route_dominated_by_delay_split"] = "yes"
        candidate_snapshot = candidate_path_group_snapshot(
            current_most_critical_group_id=group["candidate_group_id"],
            candidate_path_groups=[group],
            cross_group_context={
                "reference_group_id": group["candidate_group_id"],
                "definition": "unit fixture",
                "relationships": [],
            },
        )

        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            "route_dominated_by_delay_split",
        ):
            _validate_evidence_bundle(_global_context_with_limits(), candidate_snapshot)

    def test_evidence_snapshot_to_dict_is_json_shape_not_flat_vector(self) -> None:
        snapshot = EvidenceFeatureSnapshot(
            benchmark_id="unit",
            global_context=global_context(),
            candidate_path_group_snapshot=candidate_path_group_snapshot(),
        )

        payload = snapshot.to_dict()

        self.assertEqual(set(payload), {"schema_version", "benchmark_id", "global_context", "candidate_path_group_snapshot"})
        self.assertNotIn("contest", payload)
        self.assertNotIn("pathology_guess", payload)

    def test_final_feature_matrix_is_llm_payload_without_benchmark_envelope(self) -> None:
        group = candidate_group()
        group["route_branches"] = [
            {
                "net": "top/raw_net_name",
                "source_pin": "top/src_reg/Q",
                "sink_pin": "top/lut/I0",
                "appears_in_path_count": 3,
                "fanout": 7,
                "detour_ratio": 1.5,
                "direct_distance_tiles": 10,
                "routed_length_tiles": 15,
                "route_pip_count": 16,
                "net_pip_count": 20,
                "route_tile_count": 9,
            }
        ]
        group["route_branch_summary"].update(
            {
                "candidate_branch_count": 2,
                "emitted_branch_count": 1,
                "route_geometry_unavailable_branch_count": 1,
            }
        )
        group["blockers"] = {
            "bel_fixed_cells": 0,
            "dont_touch_cells": 0,
            "loc_fixed_cells": 0,
            "lock_pins_luts": 0,
            "mark_debug_nets": 0,
            "pblock_overlap_status": {
                "collected": False,
                "reason": "pblock_overlap_query_not_collected",
            },
            "logic_pin_context": {
                "source": "debug",
                "lut_cells": 1,
                "lut_input_size_histogram": {"lut1": 0, "lut2": 1},
            },
        }
        group["congestion_and_pressure_overlap"]["rapidwright_pressure"] = {
            "source": "debug pressure overlap",
            "computed": True,
            "regions": [
                {
                    "region_id": "rw_pressure_1",
                    "fraction_candidate_route_pips_inside": 0.1875,
                    "path_group_pips_inside_region": 12,
                },
                {
                    "region_id": "rw_pressure_2",
                    "fraction_candidate_route_pips_inside": 0.125,
                    "path_group_pips_inside_region": 8,
                },
                {
                    "region_id": "rw_pressure_3",
                    "fraction_candidate_route_pips_inside": 0.30,
                    "path_group_pips_inside_region": 20,
                },
                {
                    "region_id": "rw_pressure_4",
                    "fraction_candidate_route_pips_inside": 0.0625,
                    "path_group_pips_inside_region": 4,
                },
                {
                    "region_id": "rw_pressure_5",
                    "fraction_candidate_route_pips_inside": 0.08,
                    "path_group_pips_inside_region": 4,
                },
                {
                    "region_id": "rw_pressure_6",
                    "fraction_candidate_route_pips_inside": 0.15,
                    "path_group_pips_inside_region": 10,
                },
                {
                    "region_id": "rw_pressure_0",
                    "fraction_candidate_route_pips_inside": 0.0,
                    "path_group_pips_inside_region": 0,
                },
            ],
        }
        context = global_context()
        context["rapidwright_routing_pressure_summary"]["top_pressure_regions"] = [
            {
                "region_id": "rw_pressure_0",
                "bbox_tiles": {"xmin": 1, "xmax": 5, "ymin": 10, "ymax": 14},
                "used_pips_in_window": 100,
                "unique_nets_crossing_window": 20,
            },
            {
                "region_id": "rw_pressure_1",
                "bbox_tiles": {"xmin": 2, "xmax": 6, "ymin": 11, "ymax": 15},
                "used_pips_in_window": 90,
                "unique_nets_crossing_window": 18,
            },
        ]
        snapshot = EvidenceFeatureSnapshot(
            benchmark_id="fixture",
            global_context=context,
            candidate_path_group_snapshot=candidate_path_group_snapshot(
                current_most_critical_group_id=group["candidate_group_id"],
                candidate_path_groups=[group],
                cross_group_context={
                    "reference_group_id": group["candidate_group_id"],
                    "definition": "unit fixture",
                    "relationships": [],
                },
            ),
        )

        matrix = final_feature_matrix_from_snapshot(snapshot)

        self.assertEqual(
            set(matrix),
            {
                "global_context",
                "candidate_path_group_snapshot",
            },
        )
        self.assertEqual(
            matrix["global_context"]["schema_version"],
            LLM_GLOBAL_CONTEXT_SCHEMA_VERSION,
        )
        self.assertEqual(matrix["global_context"]["benchmark_id"], "fixture")
        pressure_summary = matrix["global_context"][
            "rapidwright_routing_pressure_summary"
        ]
        self.assertNotIn("top_pressure_regions", pressure_summary)
        self.assertEqual(
            pressure_summary["pressure_region_table"],
            {
                "columns": [
                    "id",
                    "xmin",
                    "xmax",
                    "ymin",
                    "ymax",
                    "used_pips",
                    "unique_nets",
                ],
                "rows": [
                    ["rw_pressure_0", 1, 5, 10, 14, 100, 20],
                    ["rw_pressure_1", 2, 6, 11, 15, 90, 18],
                ],
            },
        )
        candidate_snapshot = matrix["candidate_path_group_snapshot"]
        self.assertEqual(
            candidate_snapshot["schema_version"],
            LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
        )
        self.assertNotIn("target_clock", candidate_snapshot)
        projected_group = candidate_snapshot["candidate_path_groups"][0]
        self.assertEqual(projected_group["criticality_rank"], 1)
        self.assertEqual(
            projected_group["path_group"]["group_kind"],
            "critical_path_branch_cluster",
        )
        self.assertEqual(projected_group["path_group"]["covered_seed_count"], 1)
        self.assertEqual(projected_group["path_group"]["group_width"], 1)
        self.assertEqual(
            projected_group["path_group"]["emit_through_object_kind"],
            "net",
        )
        self.assertNotIn("selector", projected_group)
        self.assertNotIn("current_rank", projected_group)
        self.assertNotIn("contains_current_absolute_worst_path", projected_group)
        self.assertEqual(projected_group["route_branches"][0]["branch_index"], 0)
        self.assertNotIn("net", projected_group["route_branches"][0])
        self.assertNotIn("source_pin", projected_group["route_branches"][0])
        self.assertNotIn("sink_pin", projected_group["route_branches"][0])
        self.assertNotIn(
            "selector_timing_sample_partial",
            projected_group["timing"],
        )
        self.assertNotIn("hold_slack_ns_for_selector", projected_group["timing"])
        self.assertEqual(
            projected_group["route_branches_partial"]["reason"],
            "route_geometry_unavailable_for_one_candidate_branch",
        )
        self.assertEqual(
            projected_group["blockers"]["pblocks_overlapped"],
            {
                "collected": False,
                "reason": "pblock_overlap_query_not_collected",
            },
        )
        pressure_overlap = projected_group["congestion_and_pressure_overlap"][
            "rapidwright_pressure"
        ]
        self.assertNotIn("regions", pressure_overlap)
        self.assertEqual(pressure_overlap["nonzero_overlap_region_count"], 6)
        self.assertEqual(
            pressure_overlap["top_overlap_regions"],
            [
                ["rw_pressure_3", 0.30, 20],
                ["rw_pressure_1", 0.1875, 12],
                ["rw_pressure_6", 0.15, 10],
                ["rw_pressure_2", 0.125, 8],
                ["rw_pressure_5", 0.08, 4],
            ],
        )
        self.assertEqual(
            pressure_overlap["overlap_distribution"],
            {"ge_0p25": 1, "ge_0p10_lt_0p25": 3, "gt_0_lt_0p10": 2},
        )
        self.assertEqual(
            pressure_overlap["summarized_tail"],
            {
                "omitted_nonzero_region_count": 1,
                "max_omitted_fraction": 0.0625,
                "max_omitted_pips": 4,
            },
        )
        for benchmark_only_key in (
            "artifacts",
            "producer_statuses",
            "timeline_json",
            "tools",
            "rapidwright_mapping_report",
        ):
            self.assertNotIn(benchmark_only_key, matrix)
        forbidden_keys = {
            "selector",
            "timing_startpoint_pin",
            "first_data_source_pin",
            "timing_endpoint_pins",
            "through_data_pins",
            "generated_group_path_tcl",
            "canonical_selector_json_sha256_prefix",
            "derived_evidence_flags",
            "relationship_reasons",
            "shared_nets",
            "shared_data_sources",
            "source_pin",
            "sink_pin",
            "net",
            "region_id",
            "source",
        }
        self.assertFalse(
            _contains_any_key(matrix, forbidden_keys),
            "LLM matrix still contains pruned construction/debug fields",
        )

    def test_final_feature_matrix_keeps_all_rank_one_cross_group_relationships(
        self,
    ) -> None:
        first = candidate_group()
        second = candidate_group(
            candidate_group_id="pg_second",
            generated_vivado_path_group_name="pg_second",
            current_rank=2,
            contains_current_absolute_worst_path=False,
        )
        snapshot = EvidenceFeatureSnapshot(
            benchmark_id="fixture",
            global_context=global_context(),
            candidate_path_group_snapshot=candidate_path_group_snapshot(
                current_most_critical_group_id=first["candidate_group_id"],
                candidate_path_groups=[first, second],
                cross_group_context={
                    "reference_group_id": first["candidate_group_id"],
                    "definition": "unit fixture",
                    "relationships": [
                        {
                            "other_candidate_group_id": "pg_second",
                            "relationship_reasons": ["shared_net"],
                            "shared_nets": ["top/raw_net"],
                            "route_overlap": {
                                "shared_route_pip_count": 4,
                                "shared_route_tile_count": 3,
                                "reference_fraction_route_pips_shared": 0.25,
                                "other_fraction_route_pips_shared": 0.5,
                            },
                        }
                    ],
                },
            ),
        )

        relationships = final_feature_matrix_from_snapshot(snapshot)[
            "candidate_path_group_snapshot"
        ]["cross_group_context"]["relationships_from_criticality_rank_1"]

        self.assertEqual(
            relationships,
            [
                {
                    "other_candidate_group_id": "pg_second",
                    "other_criticality_rank": 2,
                    "route_overlap": {
                        "shared_route_pip_count": 4,
                        "shared_route_tile_count": 3,
                        "reference_fraction_route_pips_shared": 0.25,
                        "other_fraction_route_pips_shared": 0.5,
                    },
                    "shared_seed_path_count": 0,
                    "shared_seed_startpoint_count": 0,
                    "shared_seed_endpoint_count": 0,
                    "shared_emit_through_object_count": 0,
                    "shared_match_anchor_resource_count": 0,
                    "shared_vivado_congestion_area_count": 0,
                    "shared_rapidwright_pressure_region_count": 0,
                    "shared_net_count": 1,
                }
            ],
        )

    def test_llm_matrix_global_context_and_snapshot_can_be_built_separately(
        self,
    ) -> None:
        snapshot = evidence_feature_snapshot_object()

        separate_matrix = {
            "global_context": build_llm_global_context(snapshot),
            "candidate_path_group_snapshot": build_llm_candidate_path_group_snapshot(
                snapshot
            ),
        }

        self.assertEqual(separate_matrix, build_llm_feature_matrix(snapshot))
        self.assertEqual(
            separate_matrix["global_context"],
            build_llm_global_context(
                snapshot.global_context,
                benchmark_id=snapshot.benchmark_id,
            ),
        )
        self.assertEqual(
            separate_matrix["candidate_path_group_snapshot"],
            build_llm_candidate_path_group_snapshot(
                snapshot.candidate_path_group_snapshot
            ),
        )

    def test_final_feature_matrix_is_a_declared_feature_artifact(self) -> None:
        self.assertEqual(
            contracts.FINAL_FEATURE_MATRIX_ARTIFACT,
            "final_feature_matrix.json",
        )
        self.assertIn(
            contracts.FINAL_FEATURE_MATRIX_ARTIFACT,
            contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES,
        )
        self.assertEqual(
            contracts.FEATURE_EXTRACTION_ARTIFACTS_BY_CONTRACT[
                "final_feature_matrix"
            ],
            contracts.FINAL_FEATURE_MATRIX_ARTIFACT,
        )

    def test_feature_extraction_artifact_contract_uses_new_path_group_artifacts(self) -> None:
        self.assertIn(
            contracts.PATH_GROUP_SEED_POOL_ARTIFACT,
            contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES,
        )
        self.assertIn(
            contracts.GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT,
            contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES,
        )
        self.assertNotIn(
            "selector_validation.json",
            contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES,
        )
        self.assertNotIn(
            "vivado_path_group_validation.json",
            contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES,
        )


def _global_context_with_limits() -> dict:
    context = global_context()
    _attach_feature_extraction_limits(
        context,
        FeatureEvidenceExtractionConfig(runtime_critical_path_count=64),
    )
    return context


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

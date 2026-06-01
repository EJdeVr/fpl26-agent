from __future__ import annotations

import unittest
from copy import deepcopy

from fpl26_agent.features.path_group_creation import (
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
)
from fpl26_agent.features.rapidwright_mapping import (
    PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA,
    RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
    RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
    RapidWrightMappingError,
    build_path_group_predicate_mapping_payload,
    validate_path_group_predicate_mapping_report,
)
from fpl26_agent.features.vivado_timing import PATH_GROUP_SEED_POOL_EXPORT_SCHEMA


class RapidWrightMappingPayloadLimitTests(unittest.TestCase):
    def test_payload_caps_representative_paths_and_objects_before_java(self) -> None:
        payload = build_path_group_predicate_mapping_payload(
            checkpoint=_checkpoint(),
            seed_pool_export=_seed_pool([_path(1), _path(2), _path(3)]),
            path_group_clustering=_clustering([_cluster_group([1, 2, 3])]),
            generated_tcl=_generated_tcl(["PG_AUTO_0"]),
            rw_mapping_max_representative_paths_per_group=1,
            rw_mapping_max_ordered_pins_per_group=8,
            rw_mapping_max_ordered_cells_per_group=8,
            rw_mapping_max_ordered_nets_per_group=1,
            rw_mapping_max_route_branch_observations_per_group=1,
        )

        group = payload["candidate_groups"][0]
        limits = group["mapping_payload_limits"]
        self.assertEqual(payload["schema_version"], PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA)
        self.assertEqual(group["representative_path_count"], 1)
        self.assertEqual(group["matching_path_count"], 3)
        self.assertEqual(limits["matching_path_count"], 3)
        self.assertEqual(limits["representative_paths_sent_count"], 1)
        self.assertEqual(limits["representative_paths_omitted_count"], 2)
        self.assertTrue(limits["payload_limited"])
        self.assertLessEqual(len(group["ordered_pins"]), 8)
        self.assertLessEqual(len(group["ordered_cells"]), 8)
        self.assertLessEqual(len(group["ordered_nets"]), 1)
        self.assertLessEqual(len(group["route_branch_observations"]), 1)
        self.assertEqual(payload["rw_route_branch_candidate_evaluation_limit"], 256)
        self.assertEqual(payload["rw_max_net_pips_for_branch_geometry"], 65536)
        self.assertEqual(payload["rw_max_branch_walk_pips"], 32768)
        self.assertEqual(payload["rw_hot_net_evaluation_limit"], 128)
        self.assertEqual(payload["rw_max_hot_net_sink_pins"], 8192)
        self.assertIn("top/src1/Q", group["ordered_pins"])
        self.assertIn("top/dst1/D", group["ordered_pins"])
        self.assertNotIn("net_source_pins", group)
        self.assertNotIn("net_sink_pins", group)

    def test_payload_cap_rejects_seed_boundary_pin_loss(self) -> None:
        with self.assertRaisesRegex(
            RapidWrightMappingError,
            "ordered_pins cap 1 is too small",
        ):
            build_path_group_predicate_mapping_payload(
                checkpoint=_checkpoint(),
                seed_pool_export=_seed_pool([_path(1)]),
                path_group_clustering=_clustering([_exact_group(1)]),
                rw_mapping_max_ordered_pins_per_group=1,
            )

    def test_mapping_uses_only_covered_seed_paths_not_whole_seed_pool(self) -> None:
        payload = build_path_group_predicate_mapping_payload(
            checkpoint=_checkpoint(),
            seed_pool_export=_seed_pool([_path(1), _path(2), _path(3)]),
            path_group_clustering=_clustering([_cluster_group([1, 2])]),
            generated_tcl=_generated_tcl(["PG_AUTO_0"]),
        )

        group = payload["candidate_groups"][0]
        self.assertEqual(group["matching_path_count"], 2)
        self.assertEqual(
            [path["path_id"] for path in group["representative_paths"]],
            ["seed_path_0001", "seed_path_0002"],
        )
        self.assertNotIn(
            "seed_path_0003",
            {path["path_id"] for path in group["covered_seed_paths"]},
        )

    def test_mapping_rejects_unknown_generated_group_kind(self) -> None:
        group = _cluster_group([1])
        group["group_kind"] = "unknown_kind"

        with self.assertRaisesRegex(
            RapidWrightMappingError,
            "unsupported path-group predicate kind",
        ):
            build_path_group_predicate_mapping_payload(
                checkpoint=_checkpoint(),
                seed_pool_export=_seed_pool([_path(1)]),
                path_group_clustering=_clustering([group]),
            )

    def test_mapping_report_validator_requires_payload_limit_metadata(self) -> None:
        payload = build_path_group_predicate_mapping_payload(
            checkpoint=_checkpoint(),
            seed_pool_export=_seed_pool([_path(1), _path(2)]),
            path_group_clustering=_clustering([_cluster_group([1, 2])]),
            generated_tcl=_generated_tcl(["PG_AUTO_0"]),
            rw_mapping_max_representative_paths_per_group=1,
            rw_mapping_max_ordered_pins_per_group=8,
            rw_mapping_max_ordered_cells_per_group=8,
            rw_mapping_max_ordered_nets_per_group=1,
            rw_mapping_max_route_branch_observations_per_group=1,
        )
        group = payload["candidate_groups"][0]
        report = _mapping_report_from_payload_group(group)
        validate_path_group_predicate_mapping_report(
            report,
            checkpoint=_checkpoint(),
            predicate_mapping_payload=payload,
        )

        malformed = deepcopy(report)
        del malformed["candidate_groups"][0]["mapping_payload_limits"]
        with self.assertRaisesRegex(
            RapidWrightMappingError,
            "mapping_payload_limits",
        ):
            validate_path_group_predicate_mapping_report(
                malformed,
                checkpoint=_checkpoint(),
                predicate_mapping_payload=payload,
            )


def _checkpoint() -> dict[str, object]:
    return {"path": "C:/tmp/example.dcp", "byte_count": 123, "sha256": "a" * 64}


def _seed_pool(paths: list[dict[str, object]]) -> dict[str, object]:
    return {
        "path_group_seed_pool_export_schema": PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
        "source": "Vivado report_timing",
        "target_clock": "clk_fpl26contest",
        "query": {"max_paths_requested": 500, "nworst_requested": 500},
        "paths": paths,
    }


def _path(rank: int) -> dict[str, object]:
    branch_limit = {
        "limit": 1024,
        "observed_count": 1,
        "emitted_count": 1,
        "omitted_count": 0,
        "complete": True,
        "truncated_by_cap": False,
    }
    return {
        "path_id": f"seed_path_{rank:04d}",
        "path_rank": rank,
        "slack_ns": -0.1 * rank,
        "requirement_ns": 4.0,
        "datapath_delay_ns": 4.0 + (0.1 * rank),
        "net_delay_ns": 2.5,
        "logic_delay_ns": 1.5 + (0.1 * rank),
        "net_delay_percent": 100.0 * 2.5 / (4.0 + (0.1 * rank)),
        "logic_delay_percent": 100.0 * (1.5 + (0.1 * rank)) / (4.0 + (0.1 * rank)),
        "logic_levels": 3,
        "setup_clock_skew_ns": -0.01 * rank,
        "timing_startpoint_pin": f"top/src{rank}/Q",
        "first_data_source_pin": f"top/src{rank}/Q",
        "timing_endpoint_pin": f"top/dst{rank}/D",
        "capture_data_pin": f"top/dst{rank}/D",
        "ordered_pins": [
            f"top/src{rank}/Q",
            f"top/lut{rank}/I0",
            f"top/lut{rank}/O",
            f"top/dst{rank}/D",
        ],
        "ordered_cells": [f"top/src{rank}", f"top/lut{rank}", f"top/dst{rank}"],
        "ordered_nets": [f"top/net_{rank}"],
        "net_source_pins": [f"top/lut{rank}/O"],
        "net_sink_pins": [f"top/dst{rank}/D"],
        "evidence_limits": {
            "source": "Vivado timing path export",
            "status": "complete",
            "paths_considered": 1,
            "source_limited": False,
            "limits": {
                "ordered_pins": branch_limit,
                "ordered_cells": branch_limit,
                "branch_records": branch_limit,
            },
            "branch_extraction": _complete_branch_extraction(),
        },
        "branch_extraction": _complete_branch_extraction(),
    }


def _clustering(groups: list[dict[str, object]]) -> dict[str, object]:
    return {"schema_version": "path_group_object_fallback_clustering_v1", "groups": groups}


def _cluster_group(ranks: list[int]) -> dict[str, object]:
    return {
        "group_name": "PG_AUTO_0",
        "group_kind": GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
        "seed_path_id": "seed_path_0001",
        "seed_rank": 1,
        "seed_slack": -0.1,
        "seed_startpoint": "top/src1/Q",
        "seed_endpoint": "top/dst1/D",
        "covered_seed_path_ids": [f"seed_path_{rank:04d}" for rank in ranks],
        "covered_seed_paths": [
            {
                "path_id": f"seed_path_{rank:04d}",
                "rank": rank,
                "slack": -0.1 * rank,
                "startpoint": f"top/src{rank}/Q",
                "endpoint": f"top/dst{rank}/D",
                "admission_reason": "seed_anchor" if rank == 1 else "proven_branch_overlap",
                "branch_overlap_status": "seed" if rank == 1 else "shared_branch",
                "emit_through_present": True,
            }
            for rank in ranks
        ],
        "from_set": [f"top/src{rank}/Q" for rank in ranks],
        "to_set": [f"top/dst{rank}/D" for rank in ranks],
        "group_width": len(ranks) * len(ranks),
        "max_group_width": 512,
        "match_anchor": {"kind": "rapidwright_branch", "resource": "BRANCH:top/shared"},
        "emit_through": {"object_kind": "net", "object_name": "top/shared"},
        "no_through_fallback": False,
    }


def _exact_group(rank: int) -> dict[str, object]:
    return {
        "group_name": "PG_AUTO_0",
        "group_kind": GROUP_KIND_EXACT_SEED_BOUNDARY,
        "seed_path_id": f"seed_path_{rank:04d}",
        "seed_rank": rank,
        "seed_slack": -0.1 * rank,
        "seed_startpoint": f"top/src{rank}/Q",
        "seed_endpoint": f"top/dst{rank}/D",
        "covered_seed_path_ids": [f"seed_path_{rank:04d}"],
        "covered_seed_paths": [
            {
                "path_id": f"seed_path_{rank:04d}",
                "rank": rank,
                "slack": -0.1 * rank,
                "startpoint": f"top/src{rank}/Q",
                "endpoint": f"top/dst{rank}/D",
                "admission_reason": "seed_anchor",
                "branch_overlap_status": "seed",
                "emit_through_present": False,
            }
        ],
        "from_set": [f"top/src{rank}/Q"],
        "to_set": [f"top/dst{rank}/D"],
        "group_width": 1,
        "max_group_width": 512,
        "match_anchor": None,
        "emit_through": None,
        "no_through_fallback": True,
    }


def _generated_tcl(group_names: list[str]) -> dict[str, object]:
    return {
        "schema_version": "path_group_generated_commands_v1",
        "groups": [
            {"group_name": group_name, "generated_tcl_text": f"group_path -name {group_name}"}
            for group_name in group_names
        ],
    }


def _complete_branch_extraction() -> dict[str, object]:
    return {
        "source": "Vivado timing path adjacent pin pairs",
        "source_limited": False,
        "paths_with_branch_pair_scan_budget_reached": 0,
        "paths_with_segment_fallback_budget_reached": 0,
        "paths_with_source_limited_branch_extraction": 0,
        "total_unscanned_adjacent_pair_count_upper_bound": 0,
        "total_segment_fallback_skipped_by_budget": 0,
    }


def _mapping_report_from_payload_group(group: dict) -> dict[str, object]:
    return {
        "schema_version": RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
        "source": RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
        "target_clock": "clk_fpl26contest",
        "checkpoint_identity": _checkpoint(),
        "candidate_group_count": 1,
        "candidate_groups": [
            {
                "candidate_group_id": group["candidate_group_id"],
                "generated_vivado_path_group_name": group[
                    "generated_vivado_path_group_name"
                ],
                "group_kind": group["group_kind"],
                "from_set": group["from_set"],
                "to_set": group["to_set"],
                "covered_seed_path_ids": group["covered_seed_path_ids"],
                "no_through_fallback": group["no_through_fallback"],
                "representative_path_count": group["representative_path_count"],
                "vivado_path_evidence_limits": group["vivado_path_evidence_limits"],
                "mapping_payload_limits": group["mapping_payload_limits"],
                "input_object_counts": {
                    "pins": len(group["ordered_pins"]),
                    "cells": len(group["ordered_cells"]),
                    "nets": len(group["ordered_nets"]),
                },
                "resolved": {
                    "pins": 0,
                    "cells": 0,
                    "nets": 0,
                    "sites": 0,
                    "tiles": 0,
                    "routed_nets": 0,
                    "pips": 0,
                },
                "unresolved": {"pins": [], "cells": [], "nets": []},
                "route_object_availability": {
                    "nets_with_physical_net": 0,
                    "nets_missing_physical_net": 0,
                    "nets_with_pips": 0,
                    "nets_without_pips": 0,
                    "unique_route_tile_count": 0,
                    "unique_route_pip_count": 0,
                },
            }
        ],
        "summary": {
            "groups_with_unresolved_objects": 0,
            "total_unresolved_pins": 0,
            "total_unresolved_cells": 0,
            "total_unresolved_nets": 0,
        },
    }


if __name__ == "__main__":
    unittest.main()

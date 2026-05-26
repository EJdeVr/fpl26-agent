from __future__ import annotations

import unittest
from copy import deepcopy

from fpl26_agent.features.candidate_groups import (
    SELECTOR_POLICY_SETUP_SAME_CLOCK_EXACT_PINS,
)
from fpl26_agent.features.contracts import (
    CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
    CandidatePathSelector,
    candidate_group_id_for_selector,
    generated_vivado_path_group_name_for_selector,
)
from fpl26_agent.features.rapidwright_mapping import (
    RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
    RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
    RapidWrightMappingError,
    build_candidate_group_mapping_payload,
    validate_rapidwright_mapping_report,
)
from fpl26_agent.features.vivado_timing import VIVADO_CRITICAL_PATH_EXPORT_SCHEMA


class RapidWrightMappingPayloadLimitTests(unittest.TestCase):
    def test_payload_caps_representative_paths_and_objects_before_java(self) -> None:
        snapshot, export = _snapshot_and_export(path_count=3)

        payload = build_candidate_group_mapping_payload(
            checkpoint=_checkpoint(),
            candidate_path_group_snapshot=snapshot,
            vivado_path_export=export,
            rw_mapping_max_representative_paths_per_group=1,
            rw_mapping_max_ordered_pins_per_group=8,
            rw_mapping_max_ordered_cells_per_group=8,
            rw_mapping_max_ordered_nets_per_group=1,
            rw_mapping_max_route_branch_observations_per_group=1,
        )

        group = payload["candidate_groups"][0]
        limits = group["mapping_payload_limits"]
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
        self.assertIn("top/src_reg/C", group["ordered_pins"])
        self.assertIn("top/src_reg/Q", group["ordered_pins"])
        self.assertIn("top/dst_reg/D", group["ordered_pins"])
        self.assertNotIn("net_source_pins", group)
        self.assertNotIn("net_sink_pins", group)

    def test_payload_cap_rejects_selector_critical_pin_loss(self) -> None:
        snapshot, export = _snapshot_and_export(path_count=1)

        with self.assertRaisesRegex(
            RapidWrightMappingError,
            "ordered_pins cap 2 is too small",
        ):
            build_candidate_group_mapping_payload(
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
                vivado_path_export=export,
                rw_mapping_max_ordered_pins_per_group=2,
            )

    def test_mapping_matches_by_timing_selector_not_first_data_source(self) -> None:
        snapshot, export = _snapshot_and_export(path_count=2)
        second_path = export["paths"][1]
        second_path["first_data_source_pin"] = "top/alternate_data/O"
        second_path["ordered_pins"] = [
            "top/src_reg/C",
            "top/alternate_data/O",
            "top/lut_2/I0",
            "top/lut_2/O",
            "top/dst_reg/D",
        ]

        payload = build_candidate_group_mapping_payload(
            checkpoint=_checkpoint(),
            candidate_path_group_snapshot=snapshot,
            vivado_path_export=export,
        )

        group = payload["candidate_groups"][0]
        self.assertEqual(group["matching_path_count"], 2)
        self.assertIn("top/src_reg/Q", group["ordered_pins"])
        self.assertIn("top/alternate_data/O", group["ordered_pins"])

    def test_mapping_rejects_unknown_selector_kind(self) -> None:
        snapshot, export = _snapshot_and_export(path_count=1)
        snapshot["candidate_path_groups"][0]["selector"]["group_kind"] = "unknown_kind"

        with self.assertRaisesRegex(
            RapidWrightMappingError,
            "unsupported candidate selector group_kind",
        ):
            build_candidate_group_mapping_payload(
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
                vivado_path_export=export,
            )

    def test_mapping_rejects_non_empty_through_data_pins(self) -> None:
        snapshot, export = _snapshot_and_export(path_count=1)
        snapshot["candidate_path_groups"][0]["selector"]["through_data_pins"] = [
            "top/lut_1/I0"
        ]

        with self.assertRaisesRegex(
            RapidWrightMappingError,
            "through_data_pins must be empty",
        ):
            build_candidate_group_mapping_payload(
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
                vivado_path_export=export,
            )

    def test_mapping_report_validator_requires_payload_limit_metadata(self) -> None:
        snapshot, export = _snapshot_and_export(path_count=2)
        payload = build_candidate_group_mapping_payload(
            checkpoint=_checkpoint(),
            candidate_path_group_snapshot=snapshot,
            vivado_path_export=export,
            rw_mapping_max_representative_paths_per_group=1,
            rw_mapping_max_ordered_pins_per_group=8,
            rw_mapping_max_ordered_cells_per_group=8,
            rw_mapping_max_ordered_nets_per_group=1,
            rw_mapping_max_route_branch_observations_per_group=1,
        )
        group = payload["candidate_groups"][0]
        report = _mapping_report_from_payload_group(group)
        validate_rapidwright_mapping_report(
            report,
            checkpoint=_checkpoint(),
            candidate_path_group_snapshot=snapshot,
        )

        malformed = deepcopy(report)
        del malformed["candidate_groups"][0]["mapping_payload_limits"]
        with self.assertRaisesRegex(
            RapidWrightMappingError,
            "mapping_payload_limits",
        ):
            validate_rapidwright_mapping_report(
                malformed,
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
            )


def _checkpoint() -> dict[str, object]:
    return {
        "path": "C:/tmp/example.dcp",
        "byte_count": 123,
        "sha256": "a" * 64,
    }


def _snapshot_and_export(*, path_count: int) -> tuple[dict, dict]:
    selector = CandidatePathSelector(
        target_clock="clk_fpl26contest",
        group_kind="exact_startpoint_to_endpoint",
        timing_startpoint_pin="top/src_reg/C",
        first_data_source_pin="top/src_reg/Q",
        through_data_pins=[],
        timing_endpoint_pins=["top/dst_reg/D"],
        selector_policy=SELECTOR_POLICY_SETUP_SAME_CLOCK_EXACT_PINS,
    )
    group_id = candidate_group_id_for_selector(selector)
    selector_payload = selector.to_canonical_dict()
    selector_payload["first_data_source_pin"] = selector.first_data_source_pin
    snapshot = {
        "schema_version": CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
        "iteration": 0,
        "target_clock": "clk_fpl26contest",
        "current_most_critical_group_id": group_id,
        "candidate_path_groups": [
            {
                "candidate_group_id": group_id,
                "generated_vivado_path_group_name": (
                    generated_vivado_path_group_name_for_selector(selector)
                ),
                "original_vivado_clock_group": "clk_fpl26contest",
                "current_rank": 1,
                "contains_current_absolute_worst_path": True,
                "selector": selector_payload,
                "timing": {},
                "evidence_limits": _complete_evidence_limits(path_count),
                "geometry": {},
                "route_branches": [],
                "fanout": {},
                "congestion_and_pressure_overlap": {},
                "blockers": {},
                "derived_evidence_flags": {},
            }
        ],
        "cross_group_context": {"reference_group_id": group_id, "relationships": []},
    }
    export = {
        "vivado_path_export_schema": VIVADO_CRITICAL_PATH_EXPORT_SCHEMA,
        "target_clock": "clk_fpl26contest",
        "paths": [_path_record(rank) for rank in range(1, path_count + 1)],
    }
    return snapshot, export


def _path_record(rank: int) -> dict[str, object]:
    return {
        "path_rank": rank,
        "timing_startpoint_pin": "top/src_reg/C",
        "first_data_source_pin": "top/src_reg/Q",
        "timing_endpoint_pin": "top/dst_reg/D",
        "capture_data_pin": "top/dst_reg/D",
        "ordered_pins": [
            "top/src_reg/C",
            "top/src_reg/Q",
            f"top/lut_{rank}/I0",
            f"top/lut_{rank}/O",
            "top/dst_reg/D",
        ],
        "ordered_cells": [
            "top/src_reg",
            f"top/lut_{rank}",
            "top/dst_reg",
        ],
        "ordered_nets": [f"top/net_{rank}"],
        "net_source_pins": [f"top/lut_{rank}/O"],
        "net_sink_pins": ["top/dst_reg/D"],
        "evidence_limits": _complete_evidence_limits(1),
        "branch_extraction": _complete_branch_extraction(),
    }


def _complete_evidence_limits(paths_considered: int) -> dict[str, object]:
    return {
        "source": "Vivado timing path export",
        "status": "complete",
        "paths_considered": paths_considered,
        "source_limited": False,
        "limits": {
            "ordered_pins": {
                "configured_limit": 1024,
                "paths_with_truncation": 0,
                "max_observed_count": 5,
                "max_emitted_count": 5,
            },
            "ordered_cells": {
                "configured_limit": 1024,
                "paths_with_truncation": 0,
                "max_observed_count": 3,
                "max_emitted_count": 3,
            },
            "branch_records": {
                "configured_limit": 1024,
                "paths_with_truncation": 0,
                "max_observed_count": 1,
                "max_emitted_count": 1,
            },
        },
        "branch_extraction": _complete_branch_extraction(),
        "notes": [],
    }


def _complete_branch_extraction() -> dict[str, object]:
    return {
        "source": "Vivado timing path adjacent pin pairs",
        "paths_considered": 1,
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

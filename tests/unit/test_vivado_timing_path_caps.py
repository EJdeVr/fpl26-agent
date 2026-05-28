from __future__ import annotations

import unittest

from fpl26_agent.feature_extraction_limits import feature_extraction_limit_hard_max
from fpl26_agent.features.path_group_creation import GROUP_KIND_EXACT_SEED_BOUNDARY
from fpl26_agent.features.rapidwright_mapping import build_path_group_predicate_mapping_payload
from fpl26_agent.features.vivado_timing import (
    PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
    VivadoTimingExportError,
    parse_vivado_critical_paths_output,
)


class VivadoTimingPathCapTests(unittest.TestCase):
    def test_parser_preserves_per_path_source_limit_metadata(self) -> None:
        export = parse_vivado_critical_paths_output(_sample_export_output())

        self.assertEqual(export.timing_path_max_ordered_pins, 2)
        path = export.paths[0]
        limits = path.evidence_limits["limits"]
        self.assertTrue(path.evidence_limits["source_limited"])
        self.assertTrue(limits["ordered_pins"]["truncated_by_cap"])
        self.assertEqual(limits["ordered_pins"]["observed_count"], 4)
        self.assertEqual(limits["ordered_pins"]["emitted_count"], 2)
        self.assertTrue(limits["branch_records"]["truncated_by_cap"])
        self.assertEqual(path.ordered_nets, ("top/net0",))
        self.assertEqual(path.net_source_pins, ("top/src_reg/Q",))
        self.assertEqual(path.net_sink_pins, ("top/dst_reg/D",))

    def test_parser_rejects_inconsistent_limit_metadata(self) -> None:
        output = _sample_export_output().replace(
            "evidence_limit_ordered_pins_emitted_count=2",
            "evidence_limit_ordered_pins_emitted_count=3",
        )

        with self.assertRaisesRegex(VivadoTimingExportError, "ordered_pins emitted_count mismatch"):
            parse_vivado_critical_paths_output(output)

    def test_predicate_payload_exposes_group_source_limits(self) -> None:
        export = parse_vivado_critical_paths_output(_sample_export_output())

        payload = build_path_group_predicate_mapping_payload(
            checkpoint=_checkpoint(),
            seed_pool_export=_seed_pool_from_export(export),
            path_group_clustering=_clustering_from_export(export),
        )

        group = payload["candidate_groups"][0]
        evidence_limits = group["vivado_path_evidence_limits"]
        self.assertTrue(evidence_limits["source_limited"])
        self.assertEqual(
            evidence_limits["limits"]["ordered_pins"]["paths_with_truncation"],
            1,
        )
        self.assertEqual(
            evidence_limits["limits"]["branch_records"]["paths_with_truncation"],
            1,
        )
        self.assertIn("capped Vivado timing-path object", evidence_limits["notes"][0])

    def test_rapidwright_payload_marks_capped_branch_observations(self) -> None:
        export = parse_vivado_critical_paths_output(_sample_export_output())

        payload = build_path_group_predicate_mapping_payload(
            checkpoint=_checkpoint(),
            seed_pool_export=_seed_pool_from_export(export),
            path_group_clustering=_clustering_from_export(export),
        )

        group = payload["candidate_groups"][0]
        self.assertTrue(group["vivado_path_evidence_limits"]["source_limited"])
        observation = group["route_branch_observations"][0]
        self.assertTrue(observation["source_limited"])
        self.assertEqual(observation["source_limit"]["omitted_count"], 1)

    def test_parser_preserves_branch_extraction_budget_metadata(self) -> None:
        export = parse_vivado_critical_paths_output(_budget_limited_export_output())

        path = export.paths[0]
        branch_extraction = path.branch_extraction
        self.assertTrue(branch_extraction["source_limited"])
        self.assertEqual(branch_extraction["status"], "budget_limited")
        self.assertEqual(branch_extraction["branch_pairs_scanned"], 1)
        self.assertEqual(
            branch_extraction["unscanned_adjacent_pair_count_upper_bound"],
            2,
        )

        payload = build_path_group_predicate_mapping_payload(
            checkpoint=_checkpoint(),
            seed_pool_export=_seed_pool_from_export(export),
            path_group_clustering=_clustering_from_export(export),
        )
        group_limits = payload["candidate_groups"][0]["vivado_path_evidence_limits"]
        group_branch = group_limits["branch_extraction"]
        self.assertTrue(group_branch["source_limited"])
        self.assertEqual(
            group_branch["paths_with_branch_pair_scan_budget_reached"],
            1,
        )

    def test_parser_rejects_malformed_branch_extraction_metadata(self) -> None:
        output = _budget_limited_export_output().replace(
            "branch_extraction_branch_pairs_scanned=1",
            "branch_extraction_branch_pairs_scanned=2",
        )

        with self.assertRaisesRegex(
            VivadoTimingExportError,
            "branch_pairs_scanned exceeds branch_pair_scan_limit",
        ):
            parse_vivado_critical_paths_output(output)

    def test_rapidwright_payload_marks_budget_limited_branch_observations(self) -> None:
        export = parse_vivado_critical_paths_output(_budget_limited_export_output())

        payload = build_path_group_predicate_mapping_payload(
            checkpoint=_checkpoint(),
            seed_pool_export=_seed_pool_from_export(export),
            path_group_clustering=_clustering_from_export(export),
        )

        observation = payload["candidate_groups"][0]["route_branch_observations"][0]
        self.assertTrue(observation["source_limited"])
        self.assertTrue(observation["branch_extraction"]["source_limited"])

    def test_config_policy_rejects_oversized_path_object_cap(self) -> None:
        hard_max = feature_extraction_limit_hard_max("timing_path_max_ordered_pins")

        with self.assertRaisesRegex(VivadoTimingExportError, "timing_path_max_ordered_pins requested value"):
            from fpl26_agent.features.vivado_timing import export_vivado_critical_paths

            export_vivado_critical_paths(
                _FailIfRunTclSession(),
                "clk_fpl26contest",
                timing_path_max_ordered_pins=hard_max + 1,
            )


class _FailIfRunTclSession:
    project_root = "."

    def run_tcl(self, *_args, **_kwargs):  # pragma: no cover - failure path helper
        raise AssertionError("run_tcl should not be called for invalid caps")


def _checkpoint() -> dict[str, object]:
    return {"path": "C:/tmp/example.dcp", "byte_count": 10, "sha256": "a" * 64}


def _seed_pool_from_export(export) -> dict[str, object]:
    return {
        "path_group_seed_pool_export_schema": PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
        "source": "Vivado report_timing",
        "target_clock": export.target_clock,
        "query": {"max_paths_requested": 1, "nworst_requested": 1},
        "paths": [path.to_dict() for path in export.paths],
    }


def _clustering_from_export(export) -> dict[str, object]:
    path = export.paths[0]
    path_id = f"seed_path_{path.path_rank:04d}"
    return {
        "schema_version": "path_group_object_fallback_clustering_v1",
        "groups": [
            {
                "group_name": "PG_AUTO_0",
                "group_kind": GROUP_KIND_EXACT_SEED_BOUNDARY,
                "seed_path_id": path_id,
                "seed_rank": path.path_rank,
                "seed_slack": path.slack_ns,
                "seed_startpoint": path.timing_startpoint_pin,
                "seed_endpoint": path.timing_endpoint_pin,
                "covered_seed_path_ids": [path_id],
                "covered_seed_paths": [
                    {
                        "path_id": path_id,
                        "rank": path.path_rank,
                        "slack": path.slack_ns,
                        "startpoint": path.timing_startpoint_pin,
                        "endpoint": path.timing_endpoint_pin,
                        "admission_reason": "seed_anchor",
                        "branch_overlap_status": "seed",
                        "emit_through_present": False,
                    }
                ],
                "from_set": [path.timing_startpoint_pin],
                "to_set": [path.timing_endpoint_pin],
                "group_width": 1,
                "max_group_width": 512,
                "match_anchor": None,
                "emit_through": None,
                "no_through_fallback": True,
            }
        ],
    }


def _sample_export_output() -> str:
    return "\n".join(
        [
            (
                "FPL26_FEATURE_TIMING_EXPORT "
                "schema_version=1 status=ok target_clock=clk_fpl26contest "
                "source=Vivado%20get_timing_paths mode=group setup=true "
                "max_paths_requested=1 nworst_requested=1 "
                "timing_path_max_ordered_pins=2 "
                "timing_path_max_ordered_cells=2 "
                "timing_path_max_branch_records=1 "
                "timing_path_branch_pair_scan_limit=4 "
                "timing_path_segment_fallback_limit=0 "
                "queried_path_count=1"
            ),
            (
                "FPL26_FEATURE_TIMING_PATH "
                "schema_version=1 path_rank=1 slack_ns=-0.100000 "
                "requirement_ns=4.000000 datapath_delay_ns=2.000000 "
                "net_delay_ns=1.000000 logic_delay_ns=1.000000 "
                "net_delay_percent=50.000000 logic_delay_percent=50.000000 "
                "logic_levels=3 original_vivado_clock_group=clk_fpl26contest "
                "timing_startpoint_pin=top/src_reg/C "
                "timing_endpoint_pin=top/dst_reg/D startpoint_clock=clk "
                "endpoint_clock=clk setup_clock_skew_ns=0.000000 "
                "clock_uncertainty_ns=0.010000 clock_pessimism_ns=0.000000 "
                "ordered_pins=top/src_reg/C|top/dst_reg/D "
                "ordered_cells=top/src_reg|top/dst_reg "
                "ordered_nets=top/net0 net_source_pins=top/src_reg/Q "
                "net_sink_pins=top/dst_reg/D "
                "first_data_source_pin=top/src_reg/Q "
                "capture_data_pin=top/dst_reg/D "
                "branch_extraction_source=Vivado%20timing%20path%20adjacent%20pin%20pairs "
                "branch_extraction_branch_pair_scan_limit=4 "
                "branch_extraction_segment_fallback_limit=0 "
                "branch_extraction_adjacent_pair_count=3 "
                "branch_extraction_candidate_inter_cell_pair_count_known=true "
                "branch_extraction_candidate_inter_cell_pair_count=2 "
                "branch_extraction_candidate_inter_cell_pair_count_seen=2 "
                "branch_extraction_branch_pairs_scanned=2 "
                "branch_extraction_branch_pairs_skipped_by_budget_known=true "
                "branch_extraction_branch_pairs_skipped_by_budget=0 "
                "branch_extraction_unscanned_adjacent_pair_count_upper_bound=0 "
                "branch_extraction_segment_fallback_attempted_count=0 "
                "branch_extraction_segment_fallback_skipped_by_budget=0 "
                "branch_extraction_resolved_immediate_count=2 "
                "branch_extraction_resolved_with_segments_count=0 "
                "branch_extraction_unresolved_no_common_net_count=0 "
                "branch_extraction_unresolved_branch_pair_count=0 "
                "branch_extraction_resolved_branch_record_count=2 "
                "branch_extraction_emitted_branch_record_count=1 "
                "branch_extraction_source_limited=false "
                "branch_extraction_status=complete "
                "branch_extraction_reason= "
                "evidence_limit_ordered_pins_limit=2 "
                "evidence_limit_ordered_pins_observed_count=4 "
                "evidence_limit_ordered_pins_emitted_count=2 "
                "evidence_limit_ordered_pins_omitted_count=2 "
                "evidence_limit_ordered_pins_complete=false "
                "evidence_limit_ordered_pins_truncated_by_cap=true "
                "evidence_limit_ordered_pins_policy=head_tail_sample_preserving_path_extremes "
                "evidence_limit_ordered_pins_reason=truncated_by_cap "
                "evidence_limit_ordered_cells_limit=2 "
                "evidence_limit_ordered_cells_observed_count=2 "
                "evidence_limit_ordered_cells_emitted_count=2 "
                "evidence_limit_ordered_cells_omitted_count=0 "
                "evidence_limit_ordered_cells_complete=true "
                "evidence_limit_ordered_cells_truncated_by_cap=false "
                "evidence_limit_ordered_cells_policy=head_tail_sample_preserving_path_extremes "
                "evidence_limit_ordered_cells_reason= "
                "evidence_limit_branch_records_limit=1 "
                "evidence_limit_branch_records_observed_count=2 "
                "evidence_limit_branch_records_emitted_count=1 "
                "evidence_limit_branch_records_omitted_count=1 "
                "evidence_limit_branch_records_complete=false "
                "evidence_limit_branch_records_truncated_by_cap=true "
                "evidence_limit_branch_records_policy=head_tail_sample_preserving_first_and_capture_branches "
                "evidence_limit_branch_records_reason=truncated_by_cap"
            ),
        ]
    )


def _budget_limited_export_output() -> str:
    return "\n".join(
        [
            (
                "FPL26_FEATURE_TIMING_EXPORT "
                "schema_version=1 status=ok target_clock=clk_fpl26contest "
                "source=Vivado%20get_timing_paths mode=group setup=true "
                "max_paths_requested=1 nworst_requested=1 "
                "timing_path_max_ordered_pins=4 "
                "timing_path_max_ordered_cells=4 "
                "timing_path_max_branch_records=4 "
                "timing_path_branch_pair_scan_limit=1 "
                "timing_path_segment_fallback_limit=0 "
                "queried_path_count=1"
            ),
            (
                "FPL26_FEATURE_TIMING_PATH "
                "schema_version=1 path_rank=1 slack_ns=-0.100000 "
                "requirement_ns=4.000000 datapath_delay_ns=2.000000 "
                "net_delay_ns=1.000000 logic_delay_ns=1.000000 "
                "net_delay_percent=50.000000 logic_delay_percent=50.000000 "
                "logic_levels=3 original_vivado_clock_group=clk_fpl26contest "
                "timing_startpoint_pin=top/src_reg/C "
                "timing_endpoint_pin=top/dst_reg/D startpoint_clock=clk "
                "endpoint_clock=clk setup_clock_skew_ns=0.000000 "
                "clock_uncertainty_ns=0.010000 clock_pessimism_ns=0.000000 "
                "ordered_pins=top/src_reg/C|top/dst_reg/D "
                "ordered_cells=top/src_reg|top/dst_reg "
                "ordered_nets=top/net0 net_source_pins=top/src_reg/Q "
                "net_sink_pins=top/dst_reg/D "
                "first_data_source_pin=top/src_reg/Q "
                "capture_data_pin=top/dst_reg/D "
                "branch_extraction_source=Vivado%20timing%20path%20adjacent%20pin%20pairs "
                "branch_extraction_branch_pair_scan_limit=1 "
                "branch_extraction_segment_fallback_limit=0 "
                "branch_extraction_adjacent_pair_count=3 "
                "branch_extraction_candidate_inter_cell_pair_count_known=false "
                "branch_extraction_candidate_inter_cell_pair_count=2 "
                "branch_extraction_candidate_inter_cell_pair_count_seen=2 "
                "branch_extraction_branch_pairs_scanned=1 "
                "branch_extraction_branch_pairs_skipped_by_budget_known=false "
                "branch_extraction_branch_pairs_skipped_by_budget=0 "
                "branch_extraction_unscanned_adjacent_pair_count_upper_bound=2 "
                "branch_extraction_segment_fallback_attempted_count=0 "
                "branch_extraction_segment_fallback_skipped_by_budget=0 "
                "branch_extraction_resolved_immediate_count=1 "
                "branch_extraction_resolved_with_segments_count=0 "
                "branch_extraction_unresolved_no_common_net_count=0 "
                "branch_extraction_unresolved_branch_pair_count=0 "
                "branch_extraction_resolved_branch_record_count=1 "
                "branch_extraction_emitted_branch_record_count=1 "
                "branch_extraction_source_limited=true "
                "branch_extraction_status=budget_limited "
                "branch_extraction_reason=budget_limited "
                "evidence_limit_ordered_pins_limit=4 "
                "evidence_limit_ordered_pins_observed_count=2 "
                "evidence_limit_ordered_pins_emitted_count=2 "
                "evidence_limit_ordered_pins_omitted_count=0 "
                "evidence_limit_ordered_pins_complete=true "
                "evidence_limit_ordered_pins_truncated_by_cap=false "
                "evidence_limit_ordered_pins_policy=head_tail_sample_preserving_path_extremes "
                "evidence_limit_ordered_pins_reason= "
                "evidence_limit_ordered_cells_limit=4 "
                "evidence_limit_ordered_cells_observed_count=2 "
                "evidence_limit_ordered_cells_emitted_count=2 "
                "evidence_limit_ordered_cells_omitted_count=0 "
                "evidence_limit_ordered_cells_complete=true "
                "evidence_limit_ordered_cells_truncated_by_cap=false "
                "evidence_limit_ordered_cells_policy=head_tail_sample_preserving_path_extremes "
                "evidence_limit_ordered_cells_reason= "
                "evidence_limit_branch_records_limit=4 "
                "evidence_limit_branch_records_observed_count=1 "
                "evidence_limit_branch_records_emitted_count=1 "
                "evidence_limit_branch_records_omitted_count=0 "
                "evidence_limit_branch_records_complete=true "
                "evidence_limit_branch_records_truncated_by_cap=false "
                "evidence_limit_branch_records_policy=head_tail_sample_preserving_first_and_capture_branches "
                "evidence_limit_branch_records_reason="
            ),
        ]
    )


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest

from fpl26_agent.features.rapidwright_mapping import (
    RapidWrightMappingError,
    apply_rapidwright_enrichment_to_snapshot,
    validate_rapidwright_enrichment_report,
)
from tests.evidence_fixtures import candidate_path_group_snapshot
from tests.unit.test_rapidwright_route_branch_evaluation_limits import (
    _checkpoint,
    _enrichment_report,
)


class RapidWrightFanoutLimitTests(unittest.TestCase):
    def test_validator_accepts_sampled_hot_net_load_geometry(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _fanout_limited_report(snapshot)

        validate_rapidwright_enrichment_report(
            report,
            checkpoint=_checkpoint(),
            candidate_path_group_snapshot=snapshot,
        )

    def test_apply_enrichment_propagates_fanout_limits(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _fanout_limited_report(snapshot)

        applied = apply_rapidwright_enrichment_to_snapshot(snapshot, report)

        group = applied["candidate_path_groups"][0]
        limits = group["evidence_limits"]
        self.assertTrue(limits["rapidwright_fanout_limited"])
        self.assertTrue(limits["fanout_limits"]["evaluation_limited"])
        self.assertTrue(limits["fanout_limits"]["sink_scan_limited"])
        self.assertEqual(group["fanout"]["max_sink_pins_per_hot_net"], 2)
        self.assertIn("fanout_limit_status", group["derived_evidence_flags"])

    def test_validator_rejects_sampled_metrics_marked_exact(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _fanout_limited_report(snapshot)
        report["candidate_groups"][0]["fanout"]["top_hot_nets"][0][
            "sampled_metrics_are_exact"
        ] = True

        with self.assertRaisesRegex(RapidWrightMappingError, "sampled metrics"):
            validate_rapidwright_enrichment_report(
                report,
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
            )

    def test_validator_rejects_sink_scan_over_limit(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _fanout_limited_report(snapshot)
        report["candidate_groups"][0]["fanout"]["top_hot_nets"][0][
            "sink_scan_inspected_count"
        ] = 3

        with self.assertRaisesRegex(RapidWrightMappingError, "exceeds limit"):
            validate_rapidwright_enrichment_report(
                report,
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
            )


def _fanout_limited_report(snapshot: dict) -> dict:
    report = _enrichment_report(snapshot)
    group_id = snapshot["candidate_path_groups"][0]["candidate_group_id"]
    hot_net = {
        "net": "top/hot_data_net",
        "fanout": 5,
        "critical_group_coverage": 1,
        "load_geometry_status": "sampled",
        "sink_scan_limit": 2,
        "sink_scan_source_count": 5,
        "sink_scan_inspected_count": 2,
        "sink_scan_omitted_count": 3,
        "sampling_policy": "rapidwright_sink_order_prefix",
        "sampled_metrics_are_exact": False,
        "sink_scan_api_materialized_full_list": True,
        "load_bbox_area_tiles2": 12,
        "driver_to_load_centroid_distance_tiles": 4.5,
    }
    fanout = {
        "source": "RapidWright netlist/connectivity",
        "hot_net_count": 2,
        "max_fanout": 5,
        "sink_cluster_score_max": 0.42,
        "sink_cluster_score_max_status": "sampled",
        "sink_cluster_score_max_metrics_are_exact": False,
        "sink_cluster_score_max_reason": "one_or_more_evaluated_hot_nets_sampled",
        "high_fanout_min": 1,
        "hot_net_evaluation_limit": 1,
        "max_emitted_hot_nets": 5,
        "max_sink_pins_per_hot_net": 2,
        "hot_net_candidates_count": 2,
        "hot_net_evaluation_count": 1,
        "hot_net_omitted_before_sink_scan_count": 1,
        "emitted_hot_net_count": 1,
        "computed_hot_net_omitted_by_emit_cap_count": 0,
        "sink_scan_exact_hot_net_count": 0,
        "sink_scan_sampled_hot_net_count": 1,
        "sink_scan_skipped_hot_net_count": 0,
        "sink_scan_unavailable_hot_net_count": 0,
        "diagnostic_count": 2,
        "diagnostic_emit_limit": 32,
        "diagnostics_omitted_by_cap_count": 0,
        "evaluation_limited": True,
        "sink_scan_limited": True,
        "source_limited": True,
        "status": "evaluation_and_sink_scan_limited",
        "top_hot_nets": [hot_net],
    }
    report_group = report["candidate_groups"][0]
    report_group["fanout"] = fanout
    report_group["fanout_details"] = {
        "source": "RapidWright netlist/connectivity",
        "top_hot_net_details": [hot_net],
    }
    report_group["fanout_diagnostics"] = [
        {
            "candidate_group_id": group_id,
            "net": "top/hot_data_net",
            "reason": "hot_net_sink_scan_limited",
            "omitted_from_snapshot": False,
            "fanout": 5,
            "critical_group_coverage": 1,
            "representative_path_rank": 1,
            "representative_net_index": 0,
            "sink_scan_limit": 2,
            "sink_scan_source_count": 5,
            "sink_scan_inspected_count": 2,
            "sink_scan_omitted_count": 3,
        },
        {
            "candidate_group_id": group_id,
            "net": "top/other_hot_net",
            "reason": "hot_net_evaluation_window_omitted",
            "omitted_from_snapshot": True,
            "fanout": 4,
            "critical_group_coverage": 1,
            "representative_path_rank": 1,
            "representative_net_index": 1,
        },
    ]
    report["summary"].update(
        {
            "groups_with_hot_fanout_nets": 1,
            "total_hot_fanout_nets": 2,
            "total_fanout_diagnostics": 2,
            "hot_net_evaluation_limit": 1,
            "max_hot_net_sink_pins": 2,
            "groups_with_hot_net_evaluation_limit": 1,
            "groups_with_sink_scan_limit": 1,
            "total_hot_net_candidates": 2,
            "total_hot_net_evaluation_count": 1,
            "total_hot_nets_omitted_before_sink_scan": 1,
            "total_computed_hot_nets_omitted_by_emit_cap": 0,
            "total_sink_scan_exact_hot_nets": 0,
            "total_sink_scan_sampled_hot_nets": 1,
            "total_sink_scan_skipped_hot_nets": 0,
            "total_sink_scan_unavailable_hot_nets": 0,
            "total_fanout_diagnostics_omitted_by_cap": 0,
        }
    )
    return report

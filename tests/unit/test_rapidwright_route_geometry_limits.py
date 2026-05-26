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
    _route_diagnostic,
)


class RapidWrightRouteGeometryLimitTests(unittest.TestCase):
    def test_validator_accepts_net_pip_limited_fallback(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _route_geometry_limited_report(snapshot)

        validate_rapidwright_enrichment_report(
            report,
            checkpoint=_checkpoint(),
            candidate_path_group_snapshot=snapshot,
        )

    def test_apply_enrichment_propagates_route_geometry_limits(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _route_geometry_limited_report(snapshot)

        applied = apply_rapidwright_enrichment_to_snapshot(snapshot, report)

        group = applied["candidate_path_groups"][0]
        self.assertEqual(len(group["route_branch_geometry_fallbacks"]), 1)
        self.assertTrue(group["route_branch_summary"]["route_geometry_limited"])
        limits = group["evidence_limits"]
        self.assertTrue(limits["rapidwright_route_geometry_limited"])
        self.assertTrue(limits["route_geometry_limits"]["route_geometry_limited"])
        self.assertIn("route_geometry_status", group["fanout"])
        self.assertIn("route_geometry_status", group["congestion_and_pressure_overlap"])

    def test_validator_rejects_fake_full_metrics_on_limited_fallback(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _route_geometry_limited_report(snapshot)
        report["candidate_groups"][0]["route_branch_geometry_fallbacks"][0][
            "detour_ratio"
        ] = 1.0

        with self.assertRaisesRegex(RapidWrightMappingError, "detour_ratio"):
            validate_rapidwright_enrichment_report(
                report,
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
            )

    def test_validator_rejects_inconsistent_partial_count(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _route_geometry_limited_report(snapshot)
        report["candidate_groups"][0]["route_branch_geometry_fallbacks"] = []

        with self.assertRaisesRegex(
            RapidWrightMappingError,
            "partial_route_geometry_branch_count",
        ):
            validate_rapidwright_enrichment_report(
                report,
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
            )


def _route_geometry_limited_report(snapshot: dict) -> dict:
    report = _enrichment_report(snapshot)
    group_id = snapshot["candidate_path_groups"][0]["candidate_group_id"]
    diagnostic = _route_diagnostic(group_id, 1, "net_pip_limit_exceeded")
    diagnostic.update(
        {
            "net_pip_count": 7,
            "max_net_pips_for_branch_geometry": 1,
            "max_branch_walk_pips": 2048,
            "visited_walk_pip_count": 0,
        }
    )
    fallback = {
        "source": "RapidWright route geometry endpoint fallback",
        "net": "top/net_1",
        "source_pin": "top/src_1/O",
        "sink_pin": "top/sink_1/I",
        "route_geometry_status": "net_pip_limited",
        "route_geometry_computed": "partial",
        "reason": "net_pip_limit_exceeded",
        "fanout": 9,
        "appears_in_path_count": 1,
        "representative_path_rank": 1,
        "representative_net_index": 1,
        "direct_distance_tiles": 11,
        "endpoint_tile_keys": ["SLICE_X0Y0", "SLICE_X11Y0"],
        "clock_like": False,
        "source_pin_resolution_mode": "mapping_bridge_exact_pin",
        "sink_pin_resolution_mode": "mapping_bridge_exact_pin",
        "net_pip_count": 7,
        "max_net_pips_for_branch_geometry": 1,
        "max_branch_walk_pips": 2048,
        "visited_walk_pip_count": 0,
    }
    enrichment_group = report["candidate_groups"][0]
    enrichment_group["route_branch_diagnostics"] = [diagnostic]
    enrichment_group["route_branch_geometry_fallbacks"] = [fallback]
    enrichment_group["route_branch_summary"].update(
        {
            "candidate_branch_count": 1,
            "candidate_evaluation_limit": 36,
            "candidate_evaluation_count": 1,
            "candidate_omitted_before_evaluation_count": 0,
            "evaluated_unavailable_count": 0,
            "computed_branch_count": 0,
            "emitted_branch_count": 0,
            "computed_branch_omitted_by_emit_cap_count": 0,
            "max_net_pips_for_branch_geometry": 1,
            "max_branch_walk_pips": 2048,
            "full_route_geometry_branch_count": 0,
            "partial_route_geometry_branch_count": 1,
            "net_pip_limited_branch_count": 1,
            "branch_walk_limited_branch_count": 0,
            "route_geometry_unavailable_branch_count": 0,
            "diagnostic_count": 1,
            "evaluation_limited": False,
            "route_geometry_limited": True,
            "source_limited": True,
            "status": "route_geometry_limited",
        }
    )
    report["summary"].update(
        {
            "total_route_branch_candidates": 1,
            "route_branch_candidate_evaluation_limit": 36,
            "groups_with_route_branch_evaluation_limit": 0,
            "total_route_branch_candidate_evaluation_count": 1,
            "total_route_branch_candidates_omitted_before_evaluation": 0,
            "total_route_branch_computed_branches": 0,
            "total_route_branch_computed_omitted_by_emit_cap": 0,
            "max_net_pips_for_branch_geometry": 1,
            "max_branch_walk_pips": 2048,
            "groups_with_route_geometry_limit": 1,
            "total_full_route_geometry_branches": 0,
            "total_partial_route_geometry_branches": 1,
            "total_net_pip_limited_branches": 1,
            "total_branch_walk_limited_branches": 0,
            "total_route_geometry_unavailable_branches": 0,
            "total_route_branch_diagnostics": 1,
        }
    )
    return report

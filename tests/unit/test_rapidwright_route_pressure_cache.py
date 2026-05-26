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


class RapidWrightRoutePressureCacheTests(unittest.TestCase):
    def test_validator_accepts_cached_full_design_route_pressure(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _cached_route_pressure_report(snapshot)

        validate_rapidwright_enrichment_report(
            report,
            checkpoint=_checkpoint(),
            candidate_path_group_snapshot=snapshot,
        )

    def test_apply_enrichment_exposes_route_pressure_cache_context(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _cached_route_pressure_report(snapshot)

        applied = apply_rapidwright_enrichment_to_snapshot(snapshot, report)

        group = applied["candidate_path_groups"][0]
        context = group["evidence_limits"]["route_pressure_context"]
        self.assertEqual(context["scope"], "full_routed_dcp")
        self.assertEqual(context["cache_status"], "hit")
        self.assertTrue(context["cache_reused"])
        pressure = group["congestion_and_pressure_overlap"]["rapidwright_pressure"]
        self.assertEqual(pressure["route_pressure_cache_status"], "hit")
        self.assertTrue(pressure["route_pressure_cache_reused"])

    def test_validator_rejects_overlap_cache_status_mismatch(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _cached_route_pressure_report(snapshot)
        report["candidate_groups"][0]["congestion_and_pressure_overlap"][
            "rapidwright_pressure"
        ]["route_pressure_cache_status"] = "computed"

        with self.assertRaisesRegex(RapidWrightMappingError, "global mismatch"):
            validate_rapidwright_enrichment_report(
                report,
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
            )

    def test_validator_rejects_inconsistent_cache_hit_metadata(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _cached_route_pressure_report(snapshot)
        report["rapidwright_routing_pressure_summary"]["cache_reused"] = False

        with self.assertRaisesRegex(RapidWrightMappingError, "cache hit metadata"):
            validate_rapidwright_enrichment_report(
                report,
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
            )


def _cached_route_pressure_report(snapshot: dict) -> dict:
    report = _enrichment_report(snapshot)
    summary = _route_pressure_summary(cache_status="hit")
    report["rapidwright_routing_pressure_summary"] = summary
    report["route_pressure_diagnostics"] = _route_pressure_diagnostics(summary)
    report["summary"].update(
        {
            "rapidwright_route_pressure_computed": True,
            "rapidwright_route_pressure_cache_status": "hit",
            "rapidwright_route_pressure_cache_lookup_status": "hit",
            "rapidwright_route_pressure_scope": "full_routed_dcp",
            "rapidwright_route_pressure_status": "cache_reused",
            "rapidwright_route_pressure_computed_count": 0,
            "rapidwright_route_pressure_cache_hit_count": 1,
            "rapidwright_route_pressure_cache_miss_count": 0,
            "rapidwright_pressure_region_count": 1,
            "groups_with_rapidwright_pressure_overlap": 1,
        }
    )
    report["candidate_groups"][0]["congestion_and_pressure_overlap"][
        "rapidwright_pressure"
    ] = {
        "source": "overlap with RapidWright pressure windows",
        "computed": True,
        "scope": "full_routed_dcp",
        "route_pressure_mode": "full_design",
        "route_pressure_cache_status": "hit",
        "route_pressure_cache_lookup_status": "hit",
        "route_pressure_cache_reused": True,
        "regions": [
            {
                "region_id": "rw_pressure_0",
                "path_group_pips_inside_region": 0,
                "fraction_worst_path_pips_inside": 0.0,
            }
        ],
    }
    return report


def _route_pressure_summary(*, cache_status: str) -> dict:
    cache_hit = cache_status == "hit"
    checkpoint = _checkpoint()
    return {
        "source": "routed_dcp",
        "computed": True,
        "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
        "scope": "full_routed_dcp",
        "route_pressure_mode": "full_design",
        "status": "cache_reused" if cache_hit else "computed",
        "cache_status": cache_status,
        "cache_lookup_status": "hit" if cache_hit else "miss",
        "cache_reused": cache_hit,
        "cache_key": {
            "checkpoint_path": checkpoint["path"],
            "checkpoint_byte_count": checkpoint["byte_count"],
            "checkpoint_sha256_prefix": checkpoint["sha256"][:16],
            "window_size_tiles": [5, 5],
            "max_route_pressure_regions": 10,
            "route_pressure_mode": "full_design",
        },
        "total_nets_visited": 12,
        "routed_nets_with_pips": 8,
        "routed_pips_considered": 44,
        "skipped_pips_without_tile": 0,
        "candidate_window_count": 9,
        "max_route_pressure_regions": 10,
        "window_size_tiles": [5, 5],
        "top_pressure_regions": [
            {
                "region_id": "rw_pressure_0",
                "bbox_tiles": {"xmin": 1, "xmax": 5, "ymin": 2, "ymax": 6},
                "used_pips_in_window": 11,
                "unique_nets_crossing_window": 4,
            }
        ],
    }


def _route_pressure_diagnostics(summary: dict) -> dict:
    return {
        "source": "routed_dcp",
        "definition": summary["definition"],
        "scope": summary["scope"],
        "route_pressure_mode": summary["route_pressure_mode"],
        "status": summary["status"],
        "cache_status": summary["cache_status"],
        "cache_lookup_status": summary["cache_lookup_status"],
        "cache_reused": summary["cache_reused"],
        "cache_key": summary["cache_key"],
        "net_policy": "all routed nets with PIPs from loaded DCP; clock and static nets included",
        "window_size_tiles": summary["window_size_tiles"],
        "total_nets_visited": summary["total_nets_visited"],
        "routed_nets_with_pips": summary["routed_nets_with_pips"],
        "routed_pips_considered": summary["routed_pips_considered"],
        "skipped_pips_without_tile": summary["skipped_pips_without_tile"],
        "candidate_window_count": summary["candidate_window_count"],
        "emitted_region_count": len(summary["top_pressure_regions"]),
    }

from __future__ import annotations

import unittest

from fpl26_agent.features.rapidwright_mapping import (
    RapidWrightMappingError,
    validate_rapidwright_enrichment_report,
    validate_route_pressure_features_report,
)
from tests.evidence_fixtures import candidate_path_group_snapshot
from tests.unit.test_rapidwright_route_branch_evaluation_limits import (
    _checkpoint,
    _enrichment_report,
)


class RapidWrightRoutePressureCacheTests(unittest.TestCase):
    def test_normal_enrichment_validator_does_not_require_route_pressure(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _enrichment_report(snapshot)
        report.pop("rapidwright_routing_pressure_summary", None)
        report.pop("route_pressure_diagnostics", None)

        validate_rapidwright_enrichment_report(
            report,
            checkpoint=_checkpoint(),
            candidate_path_group_snapshot=snapshot,
        )

    def test_standalone_route_pressure_validator_accepts_cached_response(self) -> None:
        report = _route_pressure_features_report(cache_status="hit")

        validate_route_pressure_features_report(report, checkpoint=_checkpoint())

    def test_standalone_route_pressure_validator_accepts_path_group_region_response(self) -> None:
        report = _route_pressure_features_report(cache_status="computed")
        summary = report["rapidwright_routing_pressure_summary"]
        for payload in (report, summary, report["route_pressure_diagnostics"]):
            payload["scope"] = "path_group_region"
            payload["route_pressure_mode"] = "path_group_region"
            payload["group_id"] = "PG_AUTO_0"
            payload["expansion_tiles"] = 12
            payload["region_bbox_tiles"] = {
                "xmin": 10,
                "xmax": 20,
                "ymin": 30,
                "ymax": 40,
            }
            payload["expanded_bbox_tiles"] = {
                "xmin": 0,
                "xmax": 32,
                "ymin": 18,
                "ymax": 52,
            }
        summary["cache_key"]["route_pressure_mode"] = "path_group_region"
        report["route_pressure_diagnostics"]["cache_key"]["route_pressure_mode"] = (
            "path_group_region"
        )

        validate_route_pressure_features_report(report, checkpoint=_checkpoint())

    def test_standalone_route_pressure_validator_rejects_uncomputed_response(self) -> None:
        report = _route_pressure_features_report(cache_status="hit")
        summary = report["rapidwright_routing_pressure_summary"]
        summary["computed"] = False
        summary["status"] = "unavailable"
        summary["reason"] = "unit_test_unavailable"
        summary["cache_status"] = "computed"
        summary["cache_lookup_status"] = "miss"
        summary["cache_reused"] = False
        diagnostics = report["route_pressure_diagnostics"]
        diagnostics["status"] = summary["status"]
        diagnostics["cache_status"] = summary["cache_status"]
        diagnostics["cache_lookup_status"] = summary["cache_lookup_status"]
        diagnostics["cache_reused"] = summary["cache_reused"]

        with self.assertRaisesRegex(RapidWrightMappingError, "computed must be true"):
            validate_route_pressure_features_report(report, checkpoint=_checkpoint())

    def test_standalone_route_pressure_validator_rejects_inconsistent_cache_hit_metadata(self) -> None:
        report = _route_pressure_features_report(cache_status="hit")
        report["rapidwright_routing_pressure_summary"]["cache_reused"] = False

        with self.assertRaisesRegex(RapidWrightMappingError, "cache hit metadata"):
            validate_route_pressure_features_report(report, checkpoint=_checkpoint())


def _route_pressure_features_report(*, cache_status: str) -> dict:
    summary = _route_pressure_summary(cache_status=cache_status)
    return {
        "schema_version": "rapidwright_route_pressure_features_v1",
        "source": "routed_dcp",
        "checkpoint_identity": _checkpoint(),
        "rapidwright_routing_pressure_summary": summary,
        "route_pressure_diagnostics": _route_pressure_diagnostics(summary),
    }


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

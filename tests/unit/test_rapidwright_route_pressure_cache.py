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
    def test_normal_enrichment_validator_does_not_require_route_utilization(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _enrichment_report(snapshot)
        report.pop("rapidwright_routing_pressure_summary", None)
        report.pop("route_pressure_diagnostics", None)

        validate_rapidwright_enrichment_report(
            report,
            checkpoint=_checkpoint(),
            candidate_path_group_snapshot=snapshot,
        )

    def test_standalone_route_utilization_validator_accepts_minimal_response(self) -> None:
        validate_route_pressure_features_report(
            _route_utilization_features_report(),
            checkpoint=_checkpoint(),
        )

    def test_standalone_route_utilization_validator_rejects_old_fields(self) -> None:
        for field in (
            "source",
            "definition",
            "computed",
            "status",
            "scope",
            "route_pressure_mode",
            "cache_metadata",
            "expansion_tiles",
            "top_pressure_regions",
            "expanded_bbox_tiles",
            "region_bbox_tiles",
            "used_pips_in_window",
            "unique_nets_crossing_window",
            "route_pressure_diagnostics",
            "rapidwright_routing_pressure_summary",
        ):
            with self.subTest(field=field):
                report = _route_utilization_features_report()
                report[field] = "old"
                with self.assertRaisesRegex(
                    RapidWrightMappingError,
                    "unsupported field",
                ):
                    validate_route_pressure_features_report(
                        report,
                        checkpoint=_checkpoint(),
                    )

    def test_standalone_route_utilization_validator_rejects_missing_group_id(self) -> None:
        report = _route_utilization_features_report()
        report.pop("candidate_group_id")

        with self.assertRaisesRegex(RapidWrightMappingError, "candidate_group_id"):
            validate_route_pressure_features_report(report, checkpoint=_checkpoint())

    def test_standalone_route_utilization_validator_rejects_fraction_outside_range(self) -> None:
        report = _route_utilization_features_report()
        report["routing_pip_utilization"]["used_pip_fraction"] = 1.25

        with self.assertRaisesRegex(RapidWrightMappingError, "between 0.0 and 1.0"):
            validate_route_pressure_features_report(report, checkpoint=_checkpoint())

    def test_standalone_route_utilization_validator_rejects_incorrect_fraction(self) -> None:
        report = _route_utilization_features_report()
        report["routing_pip_utilization"]["used_pip_fraction"] = 0.5

        with self.assertRaisesRegex(RapidWrightMappingError, "does not match"):
            validate_route_pressure_features_report(report, checkpoint=_checkpoint())

    def test_standalone_route_utilization_validator_treats_utilization_as_fraction(self) -> None:
        report = _route_utilization_features_report()
        self.assertLess(report["routing_pip_utilization"]["used_pip_fraction"], 1.0)
        self.assertLess(
            report["sliding_window_pip_utilization"]["used_pip_fraction"]["p90"],
            1.0,
        )

        validate_route_pressure_features_report(report, checkpoint=_checkpoint())


def _route_utilization_features_report() -> dict:
    return {
        "schema_version": "rapidwright_route_utilization_features_v1",
        "checkpoint_identity": _checkpoint(),
        "candidate_group_id": "PG_AUTO_0",
        "route_utilization_bbox_tiles": {
            "xmin": 1,
            "xmax": 8,
            "ymin": 2,
            "ymax": 9,
        },
        "routing_pip_utilization": {
            "available_pip_count": 176,
            "used_pip_count": 44,
            "used_pip_fraction": 0.25,
            "unique_routed_net_count": 8,
        },
        "sliding_window_pip_utilization": {
            "window_size_tiles": {
                "width": 5,
                "height": 7,
            },
            "window_count": 9,
            "used_pip_fraction": {
                "min": 0.0,
                "median": 0.125,
                "p90": 0.25,
                "max": 0.25,
            },
        },
    }

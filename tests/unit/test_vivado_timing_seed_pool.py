from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.feature_extraction_limits import feature_extraction_limit_hard_max
from fpl26_agent.features.vivado_timing import (
    PATH_GROUP_SEED_POOL_ARTIFACT,
    PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
    VivadoTimingExportError,
    export_path_group_seed_pool,
    parse_path_group_seed_pool_output,
)


class VivadoTimingSeedPoolTests(unittest.TestCase):
    def test_parser_accepts_valid_seed_pool_with_segment_evidence(self) -> None:
        export = parse_path_group_seed_pool_output(_seed_pool_output())

        self.assertEqual(export.target_clock, "clk_fpl26contest")
        self.assertEqual(export.query_mode, "path_group_seed_pool")
        self.assertTrue(export.setup)
        self.assertEqual(export.max_paths_requested, 100)
        self.assertEqual(export.nworst_requested, 100)
        self.assertTrue(export.unique_pins)
        self.assertEqual(export.sort_by, "slack")
        self.assertEqual(export.slack_lesser_than, 0.0)
        self.assertEqual(export.slack_filter_applied_in, "vivado")
        self.assertTrue(export.no_report_unconstrained)
        self.assertEqual(export.queried_path_count, 2)
        self.assertEqual(export.failing_path_count, 2)
        self.assertEqual([path.path_rank for path in export.paths], [1, 2])
        self.assertEqual([path.slack_ns for path in export.paths], [-0.2, -0.1])
        self.assertTrue(all(path.slack_ns < 0.0 for path in export.paths))
        first = export.paths[0]
        self.assertEqual(len(first.ordered_nets), len(first.net_source_pins))
        self.assertEqual(len(first.ordered_nets), len(first.net_sink_pins))

        payload = export.to_dict()
        self.assertEqual(
            payload["path_group_seed_pool_export_schema"],
            PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
        )
        self.assertEqual(payload["query"]["mode"], "path_group_seed_pool")

    def test_parser_allows_empty_seed_pool(self) -> None:
        export = parse_path_group_seed_pool_output(
            _seed_pool_output(path_lines=(), queried=0, failing=0)
        )

        self.assertEqual(export.queried_path_count, 0)
        self.assertEqual(export.failing_path_count, 0)
        self.assertEqual(export.paths, ())

    def test_parser_rejects_missing_or_duplicate_header(self) -> None:
        path_only = _path_record(1, -0.1, "top/dst1/D")

        with self.assertRaisesRegex(VivadoTimingExportError, "Missing"):
            parse_path_group_seed_pool_output(path_only)

        duplicate = "\n".join(
            [
                _seed_pool_header(queried=0, failing=0),
                _seed_pool_header(queried=0, failing=0),
            ]
        )
        with self.assertRaisesRegex(VivadoTimingExportError, "Duplicate"):
            parse_path_group_seed_pool_output(duplicate)

    def test_parser_rejects_count_mismatch(self) -> None:
        output = _seed_pool_output(queried=3)

        with self.assertRaisesRegex(VivadoTimingExportError, "count mismatch"):
            parse_path_group_seed_pool_output(output)

    def test_parser_rejects_non_failing_vivado_filtered_seed_path(self) -> None:
        output = _seed_pool_output(
            path_lines=(
                _path_record(1, -0.2, "top/dst1/D"),
                _path_record(2, 0.01, "top/dst2/D"),
            )
        )

        with self.assertRaisesRegex(VivadoTimingExportError, "non-failing"):
            parse_path_group_seed_pool_output(output)

    def test_parser_applies_documented_python_slack_filter(self) -> None:
        output = _seed_pool_output(
            path_lines=(
                _path_record(1, -0.2, "top/dst1/D"),
                _path_record(2, 0.01, "top/dst2/D"),
            ),
            slack_lesser_than="",
            slack_filter_applied_in="python",
            queried=2,
            failing=1,
            filtered=1,
        )

        export = parse_path_group_seed_pool_output(output)

        self.assertEqual(export.queried_path_count, 2)
        self.assertEqual(export.failing_path_count, 1)
        self.assertEqual(export.filtered_non_failing_path_count, 1)
        self.assertEqual(len(export.paths), 1)
        self.assertEqual(export.paths[0].slack_ns, -0.2)

    def test_parser_rejects_malformed_segment_evidence(self) -> None:
        malformed_path = _path_record(1, -0.2, "top/dst1/D").replace(
            "net_sink_pins=top/dst1/D",
            "net_sink_pins=top/dst1/D|top/extra/D",
        )
        output = _seed_pool_output(path_lines=(malformed_path,), queried=1, failing=1)

        with self.assertRaisesRegex(VivadoTimingExportError, "must align"):
            parse_path_group_seed_pool_output(output)

    def test_parser_rejects_missing_or_invalid_query_metadata(self) -> None:
        replacements = (
            (" unique_pins=true", " unique_pins=false", "unique_pins"),
            (" sort_by=slack", " sort_by=group", "sort_by"),
            (
                " no_report_unconstrained=true",
                " no_report_unconstrained=false",
                "no_report_unconstrained",
            ),
            (" slack_filter_applied_in=vivado", "", "slack_filter_applied_in"),
        )
        for old, new, expected in replacements:
            with self.subTest(expected=expected):
                output = _seed_pool_output().replace(old, new)
                with self.assertRaisesRegex(VivadoTimingExportError, expected):
                    parse_path_group_seed_pool_output(output)

    def test_export_function_rejects_invalid_limits_before_running_tcl(self) -> None:
        session = _FailIfRunTclSession()

        with self.assertRaisesRegex(
            VivadoTimingExportError,
            "path_group_seed_pool_size requested value",
        ):
            export_path_group_seed_pool(
                session,
                "clk_fpl26contest",
                seed_pool_size=feature_extraction_limit_hard_max(
                    "path_group_seed_pool_size"
                )
                + 1,
            )
        with self.assertRaisesRegex(
            VivadoTimingExportError,
            "path_group_seed_pool_nworst requested value",
        ):
            export_path_group_seed_pool(
                session,
                "clk_fpl26contest",
                seed_pool_nworst=feature_extraction_limit_hard_max(
                    "path_group_seed_pool_nworst"
                )
                + 1,
            )
        with self.assertRaisesRegex(VivadoTimingExportError, "must be positive"):
            export_path_group_seed_pool(session, "clk_fpl26contest", seed_pool_size=0)

    def test_tcl_seed_pool_proc_uses_read_only_failing_query_shape(self) -> None:
        body = _seed_pool_proc_body()

        self.assertIn("proc fpl26_export_path_group_seed_pool", body)
        self.assertIn("-unique_pins", body)
        self.assertIn("-sort_by slack", body)
        self.assertIn("-slack_lesser_than 0.0", body)
        self.assertIn("-no_report_unconstrained", body)
        self.assertIn("FPL26_PATH_GROUP_SEED_POOL_EXPORT", body)
        self.assertNotIn("set_false_path", body)
        self.assertNotIn("group_path", body)
        self.assertNotIn("report_timing -group", body)


class _FailIfRunTclSession:
    project_root = "."

    def run_tcl(self, *_args, **_kwargs):  # pragma: no cover - failure helper
        raise AssertionError("run_tcl should not be called for invalid limits")


def _seed_pool_output(
    *,
    path_lines: tuple[str, ...] | None = None,
    queried: int = 2,
    failing: int = 2,
    filtered: int = 0,
    slack_lesser_than: str = "0.0",
    slack_filter_applied_in: str = "vivado",
) -> str:
    if path_lines is None:
        path_lines = (
            _path_record(1, -0.2, "top/dst1/D"),
            _path_record(2, -0.1, "top/dst2/D"),
        )
    return "\n".join(
        (
            _seed_pool_header(
                queried=queried,
                failing=failing,
                filtered=filtered,
                slack_lesser_than=slack_lesser_than,
                slack_filter_applied_in=slack_filter_applied_in,
            ),
            *path_lines,
        )
    )


def _seed_pool_header(
    *,
    queried: int,
    failing: int,
    filtered: int = 0,
    slack_lesser_than: str = "0.0",
    slack_filter_applied_in: str = "vivado",
) -> str:
    return (
        "FPL26_PATH_GROUP_SEED_POOL_EXPORT "
        "schema_version=1 status=ok target_clock=clk_fpl26contest "
        "source=Vivado%20get_timing_paths mode=path_group_seed_pool "
        "setup=true max_paths_requested=100 nworst_requested=100 "
        "unique_pins=true sort_by=slack "
        f"slack_lesser_than={slack_lesser_than} "
        f"slack_filter_applied_in={slack_filter_applied_in} "
        "no_report_unconstrained=true "
        "timing_path_max_ordered_pins=8 "
        "timing_path_max_ordered_cells=8 "
        "timing_path_max_branch_records=8 "
        "timing_path_branch_pair_scan_limit=4 "
        "timing_path_segment_fallback_limit=0 "
        f"queried_path_count={queried} "
        f"failing_path_count={failing} "
        f"filtered_non_failing_path_count={filtered}"
    )


def _path_record(rank: int, slack: float, endpoint: str) -> str:
    source_pin = "top/src_reg/Q"
    net_name = f"top/net{rank}"
    return (
        "FPL26_FEATURE_TIMING_PATH "
        f"schema_version=1 path_rank={rank} slack_ns={slack:.6f} "
        "requirement_ns=4.000000 datapath_delay_ns=2.000000 "
        "net_delay_ns=1.000000 logic_delay_ns=1.000000 "
        "net_delay_percent=50.000000 logic_delay_percent=50.000000 "
        "logic_levels=3 original_vivado_clock_group=clk_fpl26contest "
        "timing_startpoint_pin=top/src_reg/C "
        f"timing_endpoint_pin={endpoint} startpoint_clock=clk "
        "endpoint_clock=clk setup_clock_skew_ns=0.000000 "
        "clock_uncertainty_ns=0.010000 clock_pessimism_ns=0.000000 "
        f"ordered_pins=top/src_reg/C|{endpoint} "
        "ordered_cells=top/src_reg|top/dst_reg "
        f"ordered_nets={net_name} net_source_pins={source_pin} "
        f"net_sink_pins={endpoint} "
        f"first_data_source_pin={source_pin} "
        f"capture_data_pin={endpoint} "
        "branch_extraction_source=Vivado%20timing%20path%20adjacent%20pin%20pairs "
        "branch_extraction_branch_pair_scan_limit=4 "
        "branch_extraction_segment_fallback_limit=0 "
        "branch_extraction_adjacent_pair_count=1 "
        "branch_extraction_candidate_inter_cell_pair_count_known=true "
        "branch_extraction_candidate_inter_cell_pair_count=1 "
        "branch_extraction_candidate_inter_cell_pair_count_seen=1 "
        "branch_extraction_branch_pairs_scanned=1 "
        "branch_extraction_branch_pairs_skipped_by_budget_known=true "
        "branch_extraction_branch_pairs_skipped_by_budget=0 "
        "branch_extraction_unscanned_adjacent_pair_count_upper_bound=0 "
        "branch_extraction_segment_fallback_attempted_count=0 "
        "branch_extraction_segment_fallback_skipped_by_budget=0 "
        "branch_extraction_resolved_immediate_count=1 "
        "branch_extraction_resolved_with_segments_count=0 "
        "branch_extraction_unresolved_no_common_net_count=0 "
        "branch_extraction_unresolved_branch_pair_count=0 "
        "branch_extraction_resolved_branch_record_count=1 "
        "branch_extraction_emitted_branch_record_count=1 "
        "branch_extraction_source_limited=false "
        "branch_extraction_status=complete "
        "branch_extraction_reason= "
        "evidence_limit_ordered_pins_limit=8 "
        "evidence_limit_ordered_pins_observed_count=2 "
        "evidence_limit_ordered_pins_emitted_count=2 "
        "evidence_limit_ordered_pins_omitted_count=0 "
        "evidence_limit_ordered_pins_complete=true "
        "evidence_limit_ordered_pins_truncated_by_cap=false "
        "evidence_limit_ordered_pins_policy=head_tail_sample_preserving_path_extremes "
        "evidence_limit_ordered_pins_reason= "
        "evidence_limit_ordered_cells_limit=8 "
        "evidence_limit_ordered_cells_observed_count=2 "
        "evidence_limit_ordered_cells_emitted_count=2 "
        "evidence_limit_ordered_cells_omitted_count=0 "
        "evidence_limit_ordered_cells_complete=true "
        "evidence_limit_ordered_cells_truncated_by_cap=false "
        "evidence_limit_ordered_cells_policy=head_tail_sample_preserving_path_extremes "
        "evidence_limit_ordered_cells_reason= "
        "evidence_limit_branch_records_limit=8 "
        "evidence_limit_branch_records_observed_count=1 "
        "evidence_limit_branch_records_emitted_count=1 "
        "evidence_limit_branch_records_omitted_count=0 "
        "evidence_limit_branch_records_complete=true "
        "evidence_limit_branch_records_truncated_by_cap=false "
        "evidence_limit_branch_records_policy=head_tail_sample_preserving_first_and_capture_branches "
        "evidence_limit_branch_records_reason="
    )


def _seed_pool_proc_body() -> str:
    root = Path(__file__).resolve().parents[2]
    helper = root / "tcl" / "feature_extraction.tcl"
    text = helper.read_text(encoding="utf-8")
    start = text.index("proc fpl26_export_path_group_seed_pool")
    end = text.index("\nproc ", start + 1)
    return text[start:end]


if __name__ == "__main__":
    unittest.main()

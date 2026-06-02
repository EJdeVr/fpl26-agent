from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.feature_extraction_limits import feature_extraction_limit_hard_max
from fpl26_agent.features.extraction import (
    FeatureEvidenceExtractionConfig,
    _export_timing_truth_snapshot_with_strategy,
)
from fpl26_agent.features.global_context import build_critical_sample_distribution
from fpl26_agent.features.vivado_timing import (
    PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
    SEED_POOL_STRATEGY_FALLBACK,
    SEED_POOL_STRATEGY_UNIQUE,
    TIMING_TRUTH_SNAPSHOT_SCHEMA,
    SeedPoolQueryStrategyState,
    VivadoTimingExportError,
    export_timing_truth_snapshot,
    parse_timing_truth_snapshot_output,
)
from fpl26_agent.sessions.vivado_session import TclRunResult, VivadoTclTimeoutError


class VivadoTimingTruthSnapshotTests(unittest.TestCase):
    def test_parser_accepts_valid_snapshot_and_derives_seed_pool(self) -> None:
        snapshot = parse_timing_truth_snapshot_output(_snapshot_output())

        self.assertEqual(snapshot.target_clock, "clk_fpl26contest")
        self.assertEqual(snapshot.query_mode, "path_group_seed_pool")
        self.assertTrue(snapshot.setup)
        self.assertEqual(snapshot.max_paths_requested, 500)
        self.assertEqual(snapshot.nworst_requested, 500)
        self.assertEqual(snapshot.queried_path_count, 2)
        self.assertEqual(snapshot.failing_path_count, 2)
        self.assertEqual(snapshot.clock_period_ns, 1.57)
        self.assertEqual([path.path_rank for path in snapshot.paths], [1, 2])
        self.assertEqual([path.path_id for path in snapshot.paths], ["seed_1", "seed_2"])
        self.assertEqual([path.slack_ns for path in snapshot.paths], [-0.2, -0.1])
        self.assertEqual(
            [path.setup_clock_skew_ns for path in snapshot.paths],
            [0.05, -0.025],
        )
        self.assertEqual(snapshot.paths[0].ordered_pins, ("top/src_reg/C", "top/dst1/D"))

        payload = snapshot.to_dict()
        self.assertEqual(payload["timing_truth_snapshot_schema"], TIMING_TRUTH_SNAPSHOT_SCHEMA)
        self.assertEqual(payload["paths"][0]["setup_clock_skew_ns"], 0.05)
        self.assertNotIn("ordered_cells", payload["paths"][0])
        self.assertNotIn("ordered_nets", payload["paths"][0])
        self.assertNotIn("net_source_pins", payload["paths"][0])
        self.assertNotIn("branch_extraction", payload["paths"][0])

        seed_pool = snapshot.to_seed_pool_export()
        self.assertEqual(
            seed_pool.to_dict()["path_group_seed_pool_export_schema"],
            PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
        )
        self.assertEqual(seed_pool.paths[0].ordered_pins, snapshot.paths[0].ordered_pins)
        self.assertEqual(seed_pool.paths[0].setup_clock_skew_ns, 0.05)
        self.assertEqual(
            seed_pool.to_dict()["paths"][0]["setup_clock_skew_ns"],
            0.05,
        )

        distribution = build_critical_sample_distribution(snapshot)
        self.assertEqual(
            distribution["clock_skew_ns"],
            {
                "min": -0.025,
                "median": 0.0125,
                "max": 0.05,
                "sample_path_count": 2,
            },
        )

    def test_parser_rejects_missing_or_duplicate_header(self) -> None:
        path_only = _path_record(1, -0.1, "top/dst1/D")

        with self.assertRaisesRegex(VivadoTimingExportError, "Missing"):
            parse_timing_truth_snapshot_output(path_only)

        duplicate = "\n".join(
            [
                _snapshot_header(queried=0, failing=0, include_summary="false"),
                _snapshot_header(queried=0, failing=0, include_summary="false"),
            ]
        )
        with self.assertRaisesRegex(VivadoTimingExportError, "Duplicate"):
            parse_timing_truth_snapshot_output(duplicate)

    def test_parser_rejects_count_mismatch_and_accepts_non_failing_seed(self) -> None:
        with self.assertRaisesRegex(VivadoTimingExportError, "count mismatch"):
            parse_timing_truth_snapshot_output(_snapshot_output(queried=3, failing=3))

        output = _snapshot_output(
            path_lines=(
                _path_record(1, -0.2, "top/dst1/D"),
                _path_record(2, 0.01, "top/dst2/D"),
            ),
            failing=1,
        )
        snapshot = parse_timing_truth_snapshot_output(output)
        self.assertEqual([path.slack_ns for path in snapshot.paths], [-0.2, 0.01])
        self.assertEqual(snapshot.failing_path_count, 1)

    def test_parser_rejects_requested_missing_summary(self) -> None:
        output = "\n".join(
            (
                _snapshot_header(queried=1, failing=1, include_summary="true"),
                _path_record(1, -0.2, "top/dst1/D"),
            )
        )
        with self.assertRaisesRegex(VivadoTimingExportError, "summary"):
            parse_timing_truth_snapshot_output(output)

    def test_parser_rejects_timing_path_missing_setup_clock_skew(self) -> None:
        output = _snapshot_output(
            path_lines=(
                _path_record(
                    1,
                    -0.2,
                    "top/dst1/D",
                    include_setup_clock_skew=False,
                ),
            ),
            queried=1,
            failing=1,
        )

        with self.assertRaisesRegex(VivadoTimingExportError, "setup_clock_skew_ns"):
            parse_timing_truth_snapshot_output(output)

    def test_export_function_rejects_invalid_limits_before_running_tcl(self) -> None:
        session = _FailIfRunTclSession()

        with self.assertRaisesRegex(
            VivadoTimingExportError,
            "path_group_seed_pool_size requested value",
        ):
            export_timing_truth_snapshot(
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
            export_timing_truth_snapshot(
                session,
                "clk_fpl26contest",
                seed_pool_nworst=feature_extraction_limit_hard_max(
                    "path_group_seed_pool_nworst"
                )
                + 1,
            )
        with self.assertRaisesRegex(VivadoTimingExportError, "must be positive"):
            export_timing_truth_snapshot(session, "clk_fpl26contest", seed_pool_size=0)

    def test_tcl_timing_truth_proc_uses_parameterized_read_only_query_shape(self) -> None:
        body = _timing_truth_proc_body()

        self.assertIn("proc fpl26_export_timing_truth_snapshot", body)
        self.assertIn("-unique_pins", body)
        self.assertIn("-sort_by slack", body)
        self.assertIn("if {$slack_filter_applied_in eq \"vivado\"}", body)
        self.assertIn("slack_filter_applied_in none", body)
        self.assertIn("-no_report_unconstrained", body)
        self.assertIn("FPL26_TIMING_TRUTH_SNAPSHOT", body)
        self.assertNotIn("list_property $path", body)
        self.assertNotIn("get_nets -segments", body)
        self.assertNotIn("group_path", body)
        self.assertNotIn("report_timing -group", body)

    def test_tcl_timing_path_fields_emit_setup_clock_skew_from_path_properties(self) -> None:
        body = _timing_path_fields_proc_body()

        self.assertIn("STARTPOINT_CLOCK_DELAY", body)
        self.assertIn("ENDPOINT_CLOCK_DELAY", body)
        self.assertIn("CLOCK_PESSIMISM", body)
        self.assertIn("setup_clock_skew_ns", body)
        self.assertIn(
            "double($endpoint_clock_delay_ns) - double($startpoint_clock_delay_ns) + double($clock_pessimism_ns)",
            body,
        )
        self.assertNotIn("report_timing", body)
        self.assertNotIn("get_timing_paths", body)

    def test_seed_pool_strategy_selects_unique_after_success(self) -> None:
        session = _RecordingSession(
            _snapshot_output(header_kwargs={"strategy": "unique_pins_500_500_probe"})
        )
        state = SeedPoolQueryStrategyState()

        snapshot = _export_timing_truth_snapshot_with_strategy(
            session,
            "clk_fpl26contest",
            checkpoint={"path": "best.dcp"},
            extraction_config=FeatureEvidenceExtractionConfig(),
            seed_pool_strategy_state=state,
            timeline=None,
            seed_pool_size=500,
            seed_pool_nworst=500,
            timing_path_max_ordered_pins=8,
        )

        self.assertEqual(state.selected_strategy, SEED_POOL_STRATEGY_UNIQUE)
        self.assertTrue(state.unique_probe_attempted)
        self.assertEqual(snapshot.query_strategy, "unique_pins_500_500_probe")
        self.assertEqual(session.timeouts, [180])
        self.assertEqual(session.opened_checkpoints, [])

    def test_seed_pool_strategy_timeout_restarts_and_uses_fallback(self) -> None:
        fallback_output = _snapshot_output(
            queried=1,
            failing=1,
            header_kwargs={
                "max_paths": 2000,
                "nworst": 1,
                "unique_pins": "false",
                "strategy": SEED_POOL_STRATEGY_FALLBACK,
            },
            path_lines=(_path_record(1, -0.2, "top/dst1/D"),),
        )
        session = _TimeoutThenRecordingSession(fallback_output)
        state = SeedPoolQueryStrategyState()

        snapshot = _export_timing_truth_snapshot_with_strategy(
            session,
            "clk_fpl26contest",
            checkpoint={"path": "best.dcp"},
            extraction_config=FeatureEvidenceExtractionConfig(),
            seed_pool_strategy_state=state,
            timeline=None,
            seed_pool_size=500,
            seed_pool_nworst=500,
            timing_path_max_ordered_pins=8,
        )

        self.assertEqual(state.selected_strategy, SEED_POOL_STRATEGY_FALLBACK)
        self.assertEqual(snapshot.query_strategy, SEED_POOL_STRATEGY_FALLBACK)
        self.assertEqual(snapshot.max_paths_requested, 2000)
        self.assertFalse(snapshot.unique_pins)
        self.assertEqual(session.terminated_reasons, ["seed_pool_unique_probe_timeout"])
        self.assertEqual(session.started_count, 1)
        self.assertEqual(session.opened_checkpoints, ["best.dcp"])

        _export_timing_truth_snapshot_with_strategy(
            session,
            "clk_fpl26contest",
            checkpoint={"path": "best.dcp"},
            extraction_config=FeatureEvidenceExtractionConfig(),
            seed_pool_strategy_state=state,
            timeline=None,
            seed_pool_size=500,
            seed_pool_nworst=500,
            timing_path_max_ordered_pins=8,
        )
        self.assertEqual(session.timeouts[-1], None)
        self.assertIn("2000 1", session.scripts[-1])
        self.assertIn("false {-} {nonunique_2000_1_after_unique_timeout}", session.scripts[-1])


class _FailIfRunTclSession:
    project_root = "."

    def run_tcl(self, *_args, **_kwargs):  # pragma: no cover - failure helper
        raise AssertionError("run_tcl should not be called for invalid limits")


class _RecordingSession:
    project_root = "."

    def __init__(self, output: str) -> None:
        self.output = output
        self.scripts: list[str] = []
        self.timeouts: list[int | float | None] = []
        self.opened_checkpoints: list[str] = []

    def run_tcl(self, script: str, **kwargs):
        self.scripts.append(script)
        self.timeouts.append(kwargs.get("timeout_sec"))
        return TclRunResult(stdout=self.output)


class _TimeoutThenRecordingSession(_RecordingSession):
    def __init__(self, output: str) -> None:
        super().__init__(output)
        self.terminated_reasons: list[str] = []
        self.started_count = 0
        self._timed_out = False

    def run_tcl(self, script: str, **kwargs):
        if not self._timed_out:
            self._timed_out = True
            self.scripts.append(script)
            self.timeouts.append(kwargs.get("timeout_sec"))
            raise VivadoTclTimeoutError(
                "timeout",
                diagnostics={"operation": "export_timing_truth_snapshot"},
            )
        return super().run_tcl(script, **kwargs)

    def terminate_process_tree(self, *, reason: str):
        self.terminated_reasons.append(reason)
        return {"reason": reason, "pid": 1234, "was_running": True}

    def start(self):
        self.started_count += 1

    def open_checkpoint(self, checkpoint: str):
        self.opened_checkpoints.append(checkpoint)


def _snapshot_output(
    *,
    path_lines: tuple[str, ...] | None = None,
    queried: int = 2,
    failing: int = 2,
    header_kwargs: dict[str, object] | None = None,
) -> str:
    if path_lines is None:
        path_lines = (
            _path_record(1, -0.2, "top/dst1/D"),
            _path_record(2, -0.1, "top/dst2/D"),
        )
    return "\n".join(
        (
            _snapshot_header(queried=queried, failing=failing, **(header_kwargs or {})),
            *path_lines,
            _summary_record(),
        )
    )


def _snapshot_header(
    *,
    queried: int,
    failing: int,
    include_summary: str = "true",
    max_paths: int = 500,
    nworst: int = 500,
    unique_pins: str = "true",
    strategy: str = "unique_pins_500_500",
) -> str:
    return (
        "FPL26_TIMING_TRUTH_SNAPSHOT "
        "schema_version=1 status=ok target_clock=clk_fpl26contest "
        "source=Vivado%20get_timing_paths mode=path_group_seed_pool "
        f"setup=true max_paths_requested={max_paths} nworst_requested={nworst} "
        f"strategy={strategy} unique_pins={unique_pins} sort_by=slack "
        "slack_lesser_than=- slack_filter_applied_in=none "
        "no_report_unconstrained=true "
        "timing_path_max_ordered_pins=8 "
        f"queried_path_count={queried} failing_path_count={failing} "
        "filtered_non_failing_path_count=0 clock_period_ns=1.570000 "
        f"include_timing_summary={include_summary}"
    )


def _summary_record() -> str:
    return (
        "FPL26_TIMING_TRUTH_SUMMARY "
        "schema_version=1 status=ok source=Vivado%20report_timing_summary "
        "target_clock=clk_fpl26contest clock_period_ns=1.570000 "
        "setup_wns_ns=-0.200000 setup_tns_ns=-2.000000 "
        "setup_num_failing_endpoints=2 hold_whs_ns=0.010000 "
        "hold_ths_ns=0.000000 hold_num_failing_endpoints=0"
    )


def _path_record(
    rank: int,
    slack: float,
    endpoint: str,
    *,
    include_setup_clock_skew: bool = True,
) -> str:
    setup_clock_skew = "setup_clock_skew_ns=0.050000 " if rank == 1 else "setup_clock_skew_ns=-0.025000 "
    optional_skew = setup_clock_skew if include_setup_clock_skew else ""
    return (
        "FPL26_FEATURE_TIMING_PATH "
        f"schema_version=1 path_rank={rank} path_id=seed_{rank} "
        f"slack_ns={slack:.6f} requirement_ns=4.000000 "
        "datapath_delay_ns=2.000000 net_delay_ns=1.000000 "
        "logic_delay_ns=1.000000 net_delay_percent=50.000000 "
        "logic_delay_percent=50.000000 logic_levels=3 "
        f"{optional_skew}"
        "original_vivado_clock_group=clk_fpl26contest "
        "timing_startpoint_pin=top/src_reg/C "
        f"timing_endpoint_pin={endpoint} ordered_pins=top/src_reg/C|{endpoint}"
    )


def _timing_truth_proc_body() -> str:
    root = Path(__file__).resolve().parents[2]
    helper = root / "tcl" / "feature_extraction.tcl"
    text = helper.read_text(encoding="utf-8")
    start = text.index("proc fpl26_export_timing_truth_snapshot")
    end = text.index("\nproc ", start + 1)
    return text[start:end]


def _timing_path_fields_proc_body() -> str:
    root = Path(__file__).resolve().parents[2]
    helper = root / "tcl" / "feature_extraction.tcl"
    text = helper.read_text(encoding="utf-8")
    start = text.index("proc fpl26_feature_timing_truth_path_fields")
    end = text.index("\nproc ", start + 1)
    return text[start:end]


if __name__ == "__main__":
    unittest.main()

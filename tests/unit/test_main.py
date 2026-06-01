from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fpl26_agent.metrics.contest_clock import ContestClockMetrics, ContestCriticalPath
from fpl26_agent.features.vivado_timing import (
    TimingTruthSeedPathRecord,
    TimingTruthSummary,
    VivadoTimingTruthSnapshot,
)
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.main import run_optimizer
from tests.evidence_fixtures import evidence_feature_snapshot_object


FIXTURES = Path(__file__).parent / "fixtures"


class MainTests(unittest.TestCase):
    def test_run_optimizer_initializes_output_and_uses_session(self) -> None:
        output_dcp = FIXTURES / "official_output.dcp"
        output_dcp.unlink(missing_ok=True)

        with patch(
            "fpl26_agent.features.extraction.extract_feature_evidence",
            side_effect=fake_extract_feature_evidence,
        ):
            with self.assertLogs("fpl26_agent.main", level="INFO") as logs:
                exit_code = run_optimizer(
                    [
                        "--input-dcp",
                        str(FIXTURES / "input_placeholder.dcp"),
                        "--output-dcp",
                        str(output_dcp),
                        "--contest-clock",
                        "clk_fpl26contest",
                        "--config",
                        str(FIXTURES / "valid_config.yaml"),
                        "--max-iterations",
                        "0",
                    ],
                    vivado_session_factory=FakeVivadoSession,
                    rw_worker_factory=FakeRwWorker,
                )

        self.assertEqual(exit_code, 0)
        self.assertTrue(output_dcp.exists())
        self.assertTrue(any("feature_extraction=" in line for line in logs.output))
        self.assertTrue(any("policy_thresholds=" in line for line in logs.output))
        self.assertTrue(any("benchmark_override_applied=" in line for line in logs.output))
        output_dcp.unlink()

    def test_run_optimizer_rejects_missing_input(self) -> None:
        with self.assertRaises(FileNotFoundError):
            run_optimizer(
                [
                    "--input-dcp",
                    str(FIXTURES / "missing.dcp"),
                    "--output-dcp",
                    str(FIXTURES / "official_output.dcp"),
                    "--contest-clock",
                    "clk_fpl26contest",
                ]
            )

    def test_run_optimizer_rejects_non_dcp_output(self) -> None:
        with self.assertRaisesRegex(ValueError, "output-dcp"):
            run_optimizer(
                [
                    "--input-dcp",
                    str(FIXTURES / "input_placeholder.dcp"),
                    "--output-dcp",
                    str(FIXTURES / "output.txt"),
                    "--contest-clock",
                    "clk_fpl26contest",
                ]
            )


if __name__ == "__main__":
    unittest.main()


class FakeVivadoSession:
    def __enter__(self) -> FakeVivadoSession:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        self.opened = Path(dcp_path)

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        return ContestClockMetrics(
            clock_name=clock_name,
            period_ns=4.0,
            wns_ns=-0.25,
            fmax_mhz=235.294118,
            path_group=clock_name,
        )

    def query_contest_critical_paths(self, clock_name: str, max_paths: int):
        return contest_paths(clock_name)

    def run_physopt_preset(
        self,
        *,
        preset_name: str,
        physopt_mode: str,
        path_group: str,
        timeout_sec: int,
    ) -> None:
        self.physopt = {
            "preset_name": preset_name,
            "physopt_mode": physopt_mode,
            "path_group": path_group,
            "timeout_sec": timeout_sec,
        }

    def save_checkpoint(self, dcp_path: str | Path) -> None:
        Path(dcp_path).write_bytes(b"fake candidate checkpoint")

    def run_fast_gate(self) -> FastGateResult:
        return FastGateResult(
            route_ok=True,
            hold_pulse=HoldPulseResult(
                hold_ok=True,
                pulse_width_ok=True,
                hold_wns_ns=0.01,
                pulse_width_violations=0,
            ),
            raw_line="fixture",
        )


class FakeRwWorker:
    def __enter__(self) -> FakeRwWorker:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        data = path.read_bytes()
        import hashlib

        return type(
            "Response",
            (),
            {
                "result": {
                    "current_path": str(path),
                    "byte_count": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            },
        )()


def contest_paths(clock_name: str):
    return (
        ContestCriticalPath(
            path_index=1,
            slack_ns=-0.1,
            requirement_ns=4.0,
            datapath_delay_ns=4.1,
            net_delay_ns=2.6,
            logic_delay_ns=1.5,
            logic_levels=3,
            group=clock_name,
            startpoint_pin="a/C",
            endpoint_pin="b/D",
            pins=("a/Q", "b/D"),
            cells=("a", "b"),
            nets=("a_to_b",),
            net_source_pins=("a/Q",),
            net_sink_pins=("b/D",),
        ),
    )


def fake_extract_feature_evidence(**kwargs):
    timing_truth = _timing_truth_snapshot(kwargs["target_clock"])
    return SimpleNamespace(
        feature_snapshot=evidence_feature_snapshot_object(),
        artifacts={
            "candidate_path_group_snapshot.json": {},
            "timing_truth_snapshot.json": timing_truth.to_dict(),
        },
        timing_truth_snapshot=timing_truth,
        path_group_branch_extraction_report=_branch_extraction_report(),
        operation_log=[{"operation": "fake_extract_feature_evidence"}],
    )


def _timing_truth_snapshot(clock_name: str) -> VivadoTimingTruthSnapshot:
    return VivadoTimingTruthSnapshot(
        target_clock=clock_name,
        query_mode="path_group_seed_pool",
        setup=True,
        max_paths_requested=200,
        nworst_requested=20,
        unique_pins=True,
        sort_by="slack",
        slack_lesser_than=0.0,
        slack_filter_applied_in="vivado",
        no_report_unconstrained=True,
        timing_path_max_ordered_pins=4096,
        queried_path_count=1,
        failing_path_count=1,
        filtered_non_failing_path_count=0,
        clock_period_ns=4.0,
        include_timing_summary=True,
        timing_summary=TimingTruthSummary(
            target_clock=clock_name,
            clock_period_ns=4.0,
            setup_wns_ns=-0.25,
            setup_tns_ns=-1.0,
            setup_num_failing_endpoints=1,
            hold_whs_ns=0.0,
            hold_ths_ns=0.0,
            hold_num_failing_endpoints=0,
        ),
        paths=(
            TimingTruthSeedPathRecord(
                path_rank=1,
                path_id="timing_path_0001",
                slack_ns=-0.1,
                requirement_ns=4.0,
                datapath_delay_ns=4.1,
                net_delay_ns=2.6,
                logic_delay_ns=1.5,
                net_delay_percent=63.4,
                logic_delay_percent=36.6,
                logic_levels=3,
                setup_clock_skew_ns=0.02,
                original_vivado_clock_group=clock_name,
                timing_startpoint_pin="a/C",
                timing_endpoint_pin="b/D",
                ordered_pins=("a/Q", "b/D"),
            ),
        ),
    )


def _branch_extraction_report() -> SimpleNamespace:
    return SimpleNamespace(
        to_dict=lambda: {
            "segments": [
                {
                    "path_rank": 1,
                    "segment_index": 0,
                    "net_name": "a_to_b",
                    "source_pin": "a/Q",
                    "sink_pin": "b/D",
                }
            ]
        }
    )

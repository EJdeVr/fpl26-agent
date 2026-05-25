from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.metrics.contest_clock import ContestClockMetrics, ContestCriticalPath
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.main import run_optimizer


FIXTURES = Path(__file__).parent / "fixtures"


class MainTests(unittest.TestCase):
    def test_run_optimizer_initializes_output_and_uses_session(self) -> None:
        output_dcp = FIXTURES / "official_output.dcp"
        output_dcp.unlink(missing_ok=True)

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

    def get_feature_snapshot(self, checkpoint, feature_extraction, contest_critical_paths):
        self.feature_extraction = feature_extraction
        self.contest_critical_paths = contest_critical_paths
        return type("Response", (), {"result": worker_feature_fixture()})()


def worker_feature_fixture():
    return {
        "schema_version": 1,
        "checkpoint_path": "fixture.dcp",
        "checkpoint_byte_count": 1,
        "checkpoint_sha256": "a" * 64,
        "lut_count": 10,
        "ff_count": 20,
        "dsp_count": 1,
        "bram_count": 2,
        "uram_count": 0,
        "cell_count": 33,
        "net_count": 44,
        "site_inst_count": 5,
        "clock_net_count": 1,
        "max_net_fanout": 7,
        "mean_net_fanout": 1.25,
        "critical_path_count": 1,
        "critical_path_source": "vivado_contest_paths",
        "net_delay_fraction_top20_mean": 0.6,
        "logic_delay_fraction_top20_mean": 0.4,
        "shared_net_count_top20": 3,
        "shared_cell_count_top20": 1,
        "max_shared_net_path_count": 2,
        "max_shared_cell_path_count": 1,
        "max_detour_ratio": 1.5,
        "mean_detour_ratio_top10": 1.2,
        "path_spread_tiles_mean": 10.0,
        "path_spread_tiles_max": 20.0,
        "critical_region_clb_site_headroom": 0.45,
        "fanout_hot_net_count": 1,
        "max_hot_net_fanout": 128,
        "fanout_cluster_score": 0.7,
        "fanout_cluster_score_max": 0.9,
        "congestion_score": 0.2,
        "clock_region_span_mean": 1.0,
        "hard_block_crossing_score": 0.0,
        "block_endpoint_mix": {"clb": 1.0},
        "route_fragility_score": 0.3,
    }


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

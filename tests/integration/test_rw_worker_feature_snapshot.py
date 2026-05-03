from __future__ import annotations

import shutil
import unittest
import uuid
from pathlib import Path

from fpl26_agent.config import load_config
from fpl26_agent.features.snapshot import build_feature_snapshot
from fpl26_agent.metrics.contest_clock import (
    ContestClockMetrics,
    ContestCriticalPath,
    parse_contest_critical_paths_output,
)
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import CheckpointIdentity
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient, RwWorkerClientError

from tests.integration.test_rw_worker_checkpoint_roundtrip import REAL_DCP, sha256_file
from tests.integration.test_rw_worker_lifecycle import (
    REPO_ROOT,
    WORK_ROOT,
    compile_worker,
    find_rapidwright_jar,
)

SECOND_REAL_DCP = (
    Path("C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks")
    / "amd_mini-isp_2025.1.dcp"
)
REAL_FEATURE_DCPS = (REAL_DCP, SECOND_REAL_DCP)


@unittest.skipIf(shutil.which("javac") is None or shutil.which("java") is None, "Java toolchain not available")
class RwWorkerFeatureSnapshotIntegrationTests(unittest.TestCase):
    def test_feature_snapshot_repeats_stably_for_loaded_public_checkpoints(self) -> None:
        missing = [dcp for dcp in REAL_FEATURE_DCPS if not dcp.is_file()]
        if missing:
            self.skipTest(f"Real benchmark DCPs not available: {missing}")
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_features_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        classes_dir.mkdir(parents=True)
        try:
            compile_worker(classes_dir)
            client = RwWorkerClient(
                classpath=[classes_dir, find_rapidwright_jar()],
                jvm_args=[f"-Duser.home={tmp.as_posix()}"],
                env={"APPDATA": str(tmp), "LOCALAPPDATA": str(tmp)},
                startup_timeout_sec=10,
                request_timeout_sec=60,
                project_root=REPO_ROOT,
            )
            client.start()
            feature_extraction = load_config().feature_extraction
            try:
                for dcp in REAL_FEATURE_DCPS:
                    with self.subTest(dcp=dcp.name):
                        checkpoint = CheckpointIdentity(
                            path=dcp,
                            byte_count=dcp.stat().st_size,
                            sha256=sha256_file(dcp),
                        )
                        client.read_checkpoint(dcp)
                        contest_paths = contest_paths_for_dcp(dcp)
                        first = client.get_feature_snapshot(
                            checkpoint,
                            feature_extraction,
                            contest_paths,
                        ).result
                        second = client.get_feature_snapshot(
                            checkpoint,
                            feature_extraction,
                            contest_paths,
                        ).result
                        first_snapshot = build_feature_snapshot(
                            benchmark_id=dcp.stem,
                            contest=contest(),
                            fast_gate=fast_gate(),
                            worker_features=first,
                            feature_extraction=load_config().feature_extraction,
                            thresholds=load_config().policy,
                        )
                        second_snapshot = build_feature_snapshot(
                            benchmark_id=dcp.stem,
                            contest=contest(),
                            fast_gate=fast_gate(),
                            worker_features=second,
                            feature_extraction=load_config().feature_extraction,
                            thresholds=load_config().policy,
                        )

                        self.assertEqual(first, second)
                        self.assertEqual(first_snapshot.to_dict(), second_snapshot.to_dict())
                        self.assertEqual(first["checkpoint_sha256"], checkpoint.sha256)
                        self.assertEqual(first["critical_path_source"], "vivado_contest_paths")
                        self.assertGreater(first["critical_path_count"], 0)
                        self.assertGreater(first["cell_count"], 0)
                        self.assertGreater(first["net_count"], 0)
                        self.assertGreater(first["net_delay_fraction_top20_mean"], 0.0)
                        self.assertGreater(first["logic_delay_fraction_top20_mean"], 0.0)
                        self.assertGreater(first["shared_net_count_top20"], 0)
                        self.assertGreater(first["shared_cell_count_top20"], 0)
                        self.assertGreater(first["max_detour_ratio"], 0.0)
                        self.assertGreater(first["mean_detour_ratio_top10"], 0.0)
                        self.assertGreater(first["path_spread_tiles_mean"], 0.0)
                        self.assertGreater(first["path_spread_tiles_max"], 0.0)
                        self.assertGreater(first["clock_region_span_mean"], 0.0)
                        self.assertGreater(first["congestion_score"], 0.0)
                        self.assertLessEqual(first["congestion_score"], 1.0)
                        self.assertGreater(first["route_fragility_score"], 0.0)
                        self.assertLessEqual(first["route_fragility_score"], 1.0)
                        self.assertGreaterEqual(first["hard_block_crossing_score"], 0.0)
                        self.assertLessEqual(first["hard_block_crossing_score"], 1.0)
                        self.assertGreaterEqual(first["critical_region_clb_site_headroom"], 0.0)
                        self.assertLessEqual(first["critical_region_clb_site_headroom"], 1.0)
                        self.assertGreaterEqual(first["fanout_cluster_score"], 0.0)
                        self.assertLessEqual(first["fanout_cluster_score"], 1.0)
                        self.assertGreaterEqual(first["fanout_cluster_score_max"], 0.0)
                        self.assertLessEqual(first["fanout_cluster_score_max"], 1.0)
                        self.assertGreaterEqual(
                            first["fanout_cluster_score_max"],
                            first["fanout_cluster_score"],
                        )
                        if first["fanout_hot_net_count"] == 0:
                            self.assertEqual(first["fanout_cluster_score"], 0.0)
                            self.assertEqual(first["fanout_cluster_score_max"], 0.0)
                            self.assertEqual(first["max_hot_net_fanout"], 0)
                        else:
                            self.assertGreater(first["max_hot_net_fanout"], 0)
                        if first["shared_net_count_top20"] > 0:
                            self.assertGreaterEqual(first["max_shared_net_path_count"], 2)
                        if first["shared_cell_count_top20"] > 0:
                            self.assertGreaterEqual(first["max_shared_cell_path_count"], 2)
                        self.assertGreaterEqual(first["max_net_fanout"], 0)
                        self.assertNotEqual(
                            first["max_detour_ratio"],
                            1.0 + first["net_delay_fraction_top20_mean"],
                        )
                        if dcp.name.startswith("vexriscv"):
                            self.assertAlmostEqual(first["max_detour_ratio"], 1.588235294117647)
                            self.assertAlmostEqual(first["mean_detour_ratio_top10"], 1.1535947712418302)
                        if dcp.name.startswith("amd_mini-isp"):
                            self.assertAlmostEqual(first["max_detour_ratio"], 3.0)
                            self.assertAlmostEqual(first["mean_detour_ratio_top10"], 1.409090909090909)
                            self.assertGreater(first["block_endpoint_mix"].get("clb"), 0.0)
                            self.assertGreater(first["block_endpoint_mix"].get("bram"), 0.0)
                            self.assertAlmostEqual(sum(first["block_endpoint_mix"].values()), 1.0)
            finally:
                client.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_feature_snapshot_requires_loaded_checkpoint(self) -> None:
        if not REAL_DCP.is_file():
            self.skipTest(f"Real benchmark DCP not available: {REAL_DCP}")
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_features_unloaded_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        classes_dir.mkdir(parents=True)
        try:
            compile_worker(classes_dir)
            checkpoint = CheckpointIdentity(
                path=REAL_DCP,
                byte_count=REAL_DCP.stat().st_size,
                sha256=sha256_file(REAL_DCP),
            )
            client = RwWorkerClient(
                classpath=[classes_dir, find_rapidwright_jar()],
                jvm_args=[f"-Duser.home={tmp.as_posix()}"],
                env={"APPDATA": str(tmp), "LOCALAPPDATA": str(tmp)},
                startup_timeout_sec=10,
                request_timeout_sec=60,
                project_root=REPO_ROOT,
            )
            client.start()
            try:
                with self.assertRaisesRegex(RwWorkerClientError, "No checkpoint is loaded"):
                    client.get_feature_snapshot(
                        checkpoint,
                        load_config().feature_extraction,
                        contest_paths_for_dcp(REAL_DCP),
                    )
            finally:
                client.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_feature_snapshot_rejects_missing_critical_path_evidence(self) -> None:
        if not REAL_DCP.is_file():
            self.skipTest(f"Real benchmark DCP not available: {REAL_DCP}")
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_features_missing_paths_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        classes_dir.mkdir(parents=True)
        try:
            compile_worker(classes_dir)
            checkpoint = CheckpointIdentity(
                path=REAL_DCP,
                byte_count=REAL_DCP.stat().st_size,
                sha256=sha256_file(REAL_DCP),
            )
            client = RwWorkerClient(
                classpath=[classes_dir, find_rapidwright_jar()],
                jvm_args=[f"-Duser.home={tmp.as_posix()}"],
                env={"APPDATA": str(tmp), "LOCALAPPDATA": str(tmp)},
                startup_timeout_sec=10,
                request_timeout_sec=60,
                project_root=REPO_ROOT,
            )
            client.start()
            try:
                client.read_checkpoint(REAL_DCP)
                with self.assertRaisesRegex(RwWorkerClientError, "contest_critical_paths"):
                    client.get_feature_snapshot(
                        checkpoint,
                        load_config().feature_extraction,
                        (),
                    )
            finally:
                client.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def contest() -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=-0.25,
        fmax_mhz=235.294118,
        path_group="clk_fpl26contest",
    )


def fast_gate() -> FastGateResult:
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


def contest_paths_for_dcp(dcp: Path) -> tuple[ContestCriticalPath, ...]:
    if dcp.name.startswith("vexriscv"):
        cells = "|".join((
            "memory_to_writeBack_MUL_LOW_reg[43]",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data[14]_i_7",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[14]_i_2",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[22]_i_2",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data[18]_i_1",
            "dataCache_1/RegFilePlugin_regFile_reg_r1_0_31_14_27_i_6",
            "RegFilePlugin_regFile_reg_r1_0_31_14_27/RAMC",
        ))
        nets = "|".join((
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[22]_i_2_0[43]",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data[14]_i_7_n_0",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[14]_i_2_n_0",
            "dataCache_1/writeBack_MulPlugin_result[50]",
            "dataCache_1/HazardSimplePlugin_writeBackWrites_payload_data[18]",
            "RegFilePlugin_regFile_reg_r1_0_31_14_27/DIC0",
        ))
        pins = "|".join((
            "memory_to_writeBack_MUL_LOW_reg[43]/Q",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data[14]_i_7/I0",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data[14]_i_7/O",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[14]_i_2/S[4]",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[14]_i_2/CO[7]",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[22]_i_2/CI",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[22]_i_2/O[3]",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data[18]_i_1/I2",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data[18]_i_1/O",
            "dataCache_1/RegFilePlugin_regFile_reg_r1_0_31_14_27_i_6/I0",
            "dataCache_1/RegFilePlugin_regFile_reg_r1_0_31_14_27_i_6/O",
            "RegFilePlugin_regFile_reg_r1_0_31_14_27/RAMC/I",
        ))
        net_source_pins = "|".join((
            "memory_to_writeBack_MUL_LOW_reg[43]/Q",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data[14]_i_7/O",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[14]_i_2/CO[7]",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[22]_i_2/O[3]",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data[18]_i_1/O",
            "dataCache_1/RegFilePlugin_regFile_reg_r1_0_31_14_27_i_6/O",
        ))
        net_sink_pins = "|".join((
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data[14]_i_7/I0",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[14]_i_2/S[4]",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data_reg[22]_i_2/CI",
            "dataCache_1/HazardSimplePlugin_writeBackBuffer_payload_data[18]_i_1/I2",
            "dataCache_1/RegFilePlugin_regFile_reg_r1_0_31_14_27_i_6/I0",
            "RegFilePlugin_regFile_reg_r1_0_31_14_27/RAMC/I",
        ))
        return parse_contest_critical_paths_output(
            "\n".join(
                captured_path_row(
                    index=index,
                    slack=-1.654,
                    requirement=1.570,
                    datapath=3.148,
                    net_delay=2.641,
                    logic_delay=0.507,
                    startpoint="memory_to_writeBack_MUL_LOW_reg[43]/C",
                    endpoint="RegFilePlugin_regFile_reg_r1_0_31_14_27/RAMC/I",
                    pins=pins,
                    cells=cells,
                    nets=nets,
                    net_source_pins=net_source_pins,
                    net_sink_pins=net_sink_pins,
                )
                for index in range(1, 4)
            )
        )
    if dcp.name.startswith("amd_mini-isp"):
        base_cells = (
            "isp_int/skidbuffer2_inst/skid_tvalid_reg",
            "isp_int/ccm_inst/pipe_3_tlast_i_1",
            "isp_int/ccm_inst/pipe_4_tlast_i_1",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/pipe_0_tuser[0]_i_1__2",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_0_i_1__0",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_0_i_1",
        )
        common_nets = (
            "isp_int/ccm_inst/skid_tvalid",
            "isp_int/ccm_inst/p_1_in",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/CEB1",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/pipe_3_tvalid_reg",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/conv_valid_reg[0]",
        )
        common_pins = (
            "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q",
            "isp_int/ccm_inst/pipe_3_tlast_i_1/I1",
            "isp_int/ccm_inst/pipe_3_tlast_i_1/O",
            "isp_int/ccm_inst/pipe_4_tlast_i_1/I2",
            "isp_int/ccm_inst/pipe_4_tlast_i_1/O",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/pipe_0_tuser[0]_i_1__2/I1",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/pipe_0_tuser[0]_i_1__2/O",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_0_i_1__0/I2",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_0_i_1__0/O",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_0_i_1/I4",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_0_i_1/O",
        )
        common_source_pins = (
            "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q",
            "isp_int/ccm_inst/pipe_3_tlast_i_1/O",
            "isp_int/ccm_inst/pipe_4_tlast_i_1/O",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/pipe_0_tuser[0]_i_1__2/O",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_0_i_1__0/O",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_0_i_1/O",
        )
        common_sink_pins = (
            "isp_int/ccm_inst/pipe_3_tlast_i_1/I1",
            "isp_int/ccm_inst/pipe_4_tlast_i_1/I2",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/pipe_0_tuser[0]_i_1__2/I1",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_0_i_1__0/I2",
            "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_0_i_1/I4",
        )
        paths = []
        endpoints = (
            ("isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_1", "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/r_en", 2.527),
            ("isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/ram_reg_bram_1", "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[3].sdpram/r_en", 2.527),
            ("isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[2].sdpram/ram_reg_bram_1", "isp_int/demosaic_inst/linebuffer_inst/linebuffer_sdpram[2].sdpram/r_en", 2.528),
        )
        for index, (endpoint_cell, endpoint_net, net_delay) in enumerate(endpoints, start=1):
            paths.append(
                captured_path_row(
                    index=index,
                    slack=-1.686,
                    requirement=1.570,
                    datapath=2.888 if index < 3 else 2.889,
                    net_delay=net_delay,
                    logic_delay=0.361,
                    startpoint="isp_int/skidbuffer2_inst/skid_tvalid_reg/C",
                    endpoint=endpoint_cell + "/ENBWREN",
                    pins="|".join(reversed(common_pins + (endpoint_cell + "/ENBWREN",))),
                    cells="|".join(base_cells + (endpoint_cell,)),
                    nets="|".join(common_nets + (endpoint_net,)),
                    net_source_pins="|".join(common_source_pins),
                    net_sink_pins="|".join(common_sink_pins + (endpoint_cell + "/ENBWREN",)),
                )
            )
        return parse_contest_critical_paths_output("\n".join(paths))
    raise AssertionError(f"No contest path fixture for {dcp}")


def captured_path_row(
    *,
    index: int,
    slack: float,
    requirement: float,
    datapath: float,
    net_delay: float,
    logic_delay: float,
    startpoint: str,
    endpoint: str,
    pins: str,
    cells: str,
    nets: str,
    net_source_pins: str,
    net_sink_pins: str,
) -> str:
    return (
        "FPL26_CONTEST_PATH schema_version=1 "
        f"index={index} slack_ns={slack:.6f} requirement_ns={requirement:.6f} "
        f"datapath_delay_ns={datapath:.6f} net_delay_ns={net_delay:.6f} "
        f"logic_delay_ns={logic_delay:.6f} logic_levels=5 "
        "group=clk_fpl26contest "
        f"startpoint_pin={startpoint} endpoint_pin={endpoint} "
        f"pins={pins} cells={cells} nets={nets} "
        f"net_source_pins={net_source_pins} net_sink_pins={net_sink_pins}"
    )


if __name__ == "__main__":
    unittest.main()

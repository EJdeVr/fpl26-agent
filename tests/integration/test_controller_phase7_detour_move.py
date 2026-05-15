from __future__ import annotations

import shutil
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any

from fpl26_agent.config import PathConfig, load_config, repo_root
from fpl26_agent.controller import (
    DETOUR_MOVE_PLANNING_NOT_AVAILABLE,
    ITERATION_BOUND,
    run_phase7_control_loop,
)
from fpl26_agent.metrics.contest_clock import ContestClockMetrics, ContestCriticalPath
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.policy.action_catalog import ActionCatalogEntry, ImplementationStatus
from fpl26_agent.recipes.detour_local_move import normalize_detour_move_params
from fpl26_agent.types import ActionId, CandidateOutcome, EquivalenceMode
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


WORK = repo_root() / "tests" / "integration" / "work" / "controller_phase7_detour_move"


class Phase7DetourMoveControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True, exist_ok=True)
        self.input_dcp = WORK / "phase7_input.dcp"
        self.output_dcp = WORK / "official_output.dcp"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.config = _loop_config()

    def tearDown(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)

    def test_forced_detour_move_records_structured_planning_rejection_without_mutation(self) -> None:
        for action_id in (
            ActionId.MOVE_DETOUR_GUIDED.value,
            ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
        ):
            with self.subTest(action_id=action_id):
                shutil.rmtree(WORK / "scratch", ignore_errors=True)
                shutil.rmtree(WORK / "artifacts", ignore_errors=True)
                self.output_dcp.unlink(missing_ok=True)
                session = Phase7FakeSession(
                    contest_metrics=[_metrics(wns=-0.25, fmax=235.294118)],
                )
                rw_worker = Phase7FakeRwWorker()

                result = run_phase7_control_loop(
                    input_dcp=self.input_dcp,
                    output_dcp=self.output_dcp,
                    contest_clock="clk_fpl26contest",
                    config=self.config,
                    run_id=f"run-{action_id.rsplit('.', 1)[-1]}",
                    max_iterations=1,
                    vivado_session_factory=lambda: session,
                    rw_worker_factory=lambda: rw_worker,
                    action_catalog=(_movement_entry(action_id),),
                )

                candidate = result.candidate_results[0]
                working = (WORK / "scratch" / "working_best_0.dcp").resolve()
                scratch = (WORK / "scratch" / "scratch_1.dcp").resolve()
                self.assertEqual(result.stop_reason, ITERATION_BOUND)
                self.assertEqual(candidate.action_id, action_id)
                self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
                self.assertEqual(
                    candidate.rejection_reason,
                    DETOUR_MOVE_PLANNING_NOT_AVAILABLE,
                )
                self.assertEqual(candidate.checkpoint_path, working)
                self.assertIsNone(candidate.scratch_dcp)
                self.assertIsNone(candidate.rollback_source)
                self.assertEqual(candidate.equivalence_mode, EquivalenceMode.EXACT_LOGICAL_HASH)
                self.assertIsNone(candidate.equivalence_ok)
                self.assertEqual(
                    candidate.action_params,
                    normalize_detour_move_params(
                        action_id=action_id,
                        params=_movement_params(fenced=action_id.endswith("fence_aware")),
                    ).to_action_params(),
                )
                self.assertEqual(session.opened, [working])
                self.assertEqual(session.route_runs, [])
                self.assertEqual(session.saved, [])
                self.assertEqual(rw_worker.reloaded, [working])
                self.assertEqual(rw_worker.detour_plan_requests, [])
                self.assertEqual(rw_worker.detour_apply_requests, [])
                self.assertFalse(scratch.exists())
                self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
                self.assertTrue(list(result.run_artifact_dir.glob("*.candidate.json")))
                self.assertFalse(list(result.equivalence_artifact_dir.glob("*.equivalence.json")))


class Phase7FakeSession:
    def __init__(self, *, contest_metrics: list[ContestClockMetrics]) -> None:
        self.contest_metrics = list(contest_metrics)
        self.opened: list[Path] = []
        self.route_runs: list[tuple[str, tuple[str, ...], tuple[str, ...], int]] = []
        self.saved: list[Path] = []

    def __enter__(self) -> Phase7FakeSession:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        self.opened.append(Path(dcp_path).resolve())

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        return self.contest_metrics.pop(0)

    def query_contest_critical_paths(self, clock_name: str, max_paths: int):
        return contest_paths(clock_name)

    def run_fast_gate(self) -> FastGateResult:
        return _fast_gate()

    def run_route_repair(
        self,
        *,
        net_names,
        pin_names=(),
        repair_mode: str,
        timeout_sec: int,
    ) -> object:
        self.route_runs.append(
            (repair_mode, tuple(net_names), tuple(pin_names), timeout_sec)
        )
        return object()

    def save_checkpoint(self, dcp_path: str | Path) -> object:
        self.saved.append(Path(dcp_path).resolve())
        return object()


class Phase7FakeRwWorker:
    def __init__(self) -> None:
        self.reloaded: list[Path] = []
        self.detour_plan_requests: list[dict[str, Any]] = []
        self.detour_apply_requests: list[dict[str, Any]] = []

    def __enter__(self) -> Phase7FakeRwWorker:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reloaded.append(path)
        identity = fingerprint_checkpoint(path)
        return _Response(
            {
                "current_path": str(identity.path),
                "byte_count": identity.byte_count,
                "sha256": identity.sha256,
            }
        )

    def get_feature_snapshot(self, checkpoint, feature_extraction, contest_critical_paths):
        return _Response(worker_feature_fixture())

    def detour_move_plan(self, **kwargs):
        self.detour_plan_requests.append(kwargs)
        raise AssertionError("P7 seam 2 must not call worker detour planning yet")

    def detour_move_apply(self, **kwargs):
        self.detour_apply_requests.append(kwargs)
        raise AssertionError("P7 seam 2 must not call worker detour apply yet")


class _Response:
    def __init__(self, result):
        self.result = result


def _movement_entry(action_id: str) -> ActionCatalogEntry:
    return ActionCatalogEntry(
        action_id=action_id,
        params=_movement_params(fenced=action_id.endswith("fence_aware")),
        estimated_runtime_sec=240 if action_id.endswith("fence_aware") else 180,
        estimated_risk="medium",
        required_equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        implementation_phase=7,
        implementation_status=ImplementationStatus.IMPLEMENTED,
        preset_ref=action_id,
    )


def _movement_params(*, fenced: bool = False) -> dict[str, Any]:
    params: dict[str, Any] = {
        "max_candidate_cells": 12,
        "max_moved_cells": 1,
        "max_candidate_sites_per_cell": 12,
        "search_radius_tiles": 12,
        "same_clock_region_required": True,
        "only_use_empty_sites": True,
        "allow_occupied_site_free_bel": False,
        "max_impacted_nets": 8,
        "max_route_repair_nets": 8,
        "min_detour_ratio": 2.5,
        "min_predicted_route_span_reduction": 0.05,
        "max_boundary_route_cost": 6.0,
        "fence_mode": "none",
        "fence_margin_tiles": 0,
        "avoid_hard_block_columns": True,
        "repair_mode": "targeted_nets_delay",
        "timeout_sec": 180,
        "preserve_unaffected_route_claims": True,
    }
    if fenced:
        params.update(
            {
                "max_candidate_cells": 24,
                "max_candidate_sites_per_cell": 24,
                "search_radius_tiles": 24,
                "max_impacted_nets": 16,
                "max_route_repair_nets": 16,
                "max_boundary_route_cost": 10.0,
                "fence_mode": "critical_path_window",
                "fence_margin_tiles": 8,
                "timeout_sec": 240,
            }
        )
    return params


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
        "net_delay_fraction_top20_mean": 0.2,
        "logic_delay_fraction_top20_mean": 0.8,
        "shared_net_count_top20": 3,
        "shared_cell_count_top20": 1,
        "max_shared_net_path_count": 2,
        "max_shared_cell_path_count": 1,
        "max_detour_ratio": 3.2,
        "mean_detour_ratio_top10": 2.9,
        "path_spread_tiles_mean": 10.0,
        "path_spread_tiles_max": 20.0,
        "critical_region_clb_site_headroom": 0.45,
        "fanout_hot_net_count": 1,
        "max_hot_net_fanout": 16,
        "fanout_cluster_score": 0.1,
        "fanout_cluster_score_max": 0.1,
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
            startpoint_pin="top/src_lut/I0",
            endpoint_pin="top/sink_ff/D",
            pins=("top/src_lut/O", "top/sink_ff/D"),
            cells=("top/src_lut", "top/sink_ff"),
            nets=("top/hot_detour_net",),
            net_source_pins=("top/src_lut/O",),
            net_sink_pins=("top/sink_ff/D",),
        ),
    )


def _loop_config():
    config = load_config()
    return replace(
        config,
        paths=PathConfig(
            output_root=WORK,
            scratch_root=WORK / "scratch",
            artifact_root=WORK / "artifacts",
            log_root=WORK / "logs",
            official_output_name="official_output.dcp",
            scratch_prefix="scratch_",
        ),
    )


def _metrics(*, wns: float, fmax: float) -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=wns,
        fmax_mhz=fmax,
        path_group="clk_fpl26contest",
    )


def _fast_gate() -> FastGateResult:
    return FastGateResult(
        route_ok=True,
        hold_pulse=HoldPulseResult(
            hold_ok=True,
            pulse_width_ok=True,
            hold_wns_ns=0.2,
            pulse_width_violations=0,
        ),
        raw_line="fixture",
    )


if __name__ == "__main__":
    unittest.main()

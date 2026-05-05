from __future__ import annotations

import os
import shutil
import unittest
from pathlib import Path

from fpl26_agent.config import repo_root
from fpl26_agent.recipes.selective_reroute import plan_selective_reroute_scope
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import ActionId
from fpl26_agent.validation.equivalence import build_logical_fingerprint


class RealVivadoSmokeTests(unittest.TestCase):
    # This smoke test intentionally stays opt-in because Codex/sandboxed
    # subprocess environments may not inherit a fully usable Vivado setup even
    # when Vivado works from the user's normal PowerShell session.
    @unittest.skipUnless(
        os.environ.get("FPL26_REAL_DCP"),
        "Set FPL26_REAL_DCP to run the read-only Vivado DCP smoke test.",
    )
    def test_open_checkpoint_query_contest_clock_and_fast_gate(self) -> None:
        dcp_path = Path(os.environ["FPL26_REAL_DCP"])
        clock_name = os.environ.get("FPL26_CONTEST_CLOCK", "clk_fpl26contest")
        vivado_executable = os.environ.get("FPL26_VIVADO_EXECUTABLE", "vivado")
        self.assertTrue(dcp_path.is_file(), dcp_path)

        session = VivadoSession(
            executable=vivado_executable,
            command_timeout_sec=900,
            startup_timeout_sec=300,
        )
        with session:
            session.open_checkpoint(dcp_path)
            metrics = session.query_contest_clock(clock_name)
            paths = session.query_contest_critical_paths(clock_name, 3)
            gate = session.run_fast_gate()

        self.assertEqual(metrics.clock_name, clock_name)
        self.assertGreater(metrics.period_ns, 0.0)
        self.assertGreater(metrics.fmax_mhz, 0.0)
        self.assertGreater(len(paths), 0)
        self.assertGreater(paths[0].net_delay_ns, 0.0)
        self.assertGreater(paths[0].logic_delay_ns, 0.0)
        self.assertGreater(len(paths[0].cells), 0)
        self.assertGreater(len(paths[0].nets), 0)
        for path in paths:
            self.assertEqual(len(path.net_source_pins), len(path.nets), path)
            self.assertEqual(len(path.net_sink_pins), len(path.nets), path)
            self.assertTrue(all(pin for pin in path.net_source_pins), path)
            self.assertTrue(all(pin for pin in path.net_sink_pins), path)
        self.assertIsInstance(gate.route_ok, bool)
        self.assertIsInstance(gate.hold_ok, bool)
        self.assertIsInstance(gate.pulse_width_ok, bool)

    @unittest.skipUnless(
        os.environ.get("FPL26_REAL_DCP"),
        "Set FPL26_REAL_DCP to run the opt-in Vivado logical EDIF stability smoke.",
    )
    def test_logical_edif_fingerprint_stable_across_repeated_exports(self) -> None:
        dcp_path = Path(os.environ["FPL26_REAL_DCP"])
        vivado_executable = os.environ.get("FPL26_VIVADO_EXECUTABLE", "vivado")
        artifact_dir = repo_root() / "tests" / "integration" / "work" / "vivado_real_equivalence"
        shutil.rmtree(artifact_dir, ignore_errors=True)
        artifact_dir.mkdir(parents=True)
        self.assertTrue(dcp_path.is_file(), dcp_path)

        session = VivadoSession(
            executable=vivado_executable,
            command_timeout_sec=900,
            startup_timeout_sec=300,
        )
        with session:
            first = build_logical_fingerprint(
                vivado_session=session,
                checkpoint_path=dcp_path,
                artifact_dir=artifact_dir,
                label="first_export",
            )
            second = build_logical_fingerprint(
                vivado_session=session,
                checkpoint_path=dcp_path,
                artifact_dir=artifact_dir,
                label="second_export",
            )

        self.assertEqual(first.fingerprint, second.fingerprint)
        self.assertGreater(first.canonical_token_count, 0)

    @unittest.skipUnless(
        os.environ.get("FPL26_REAL_DCP") and os.environ.get("FPL26_REAL_P5_PHYSOPT_SMOKE"),
        "Set FPL26_REAL_DCP and FPL26_REAL_P5_PHYSOPT_SMOKE=1 to run the mutating P5 physopt smoke.",
    )
    def test_p5_physopt_runtime_smoke_on_scratch_copy(self) -> None:
        source_dcp = Path(os.environ["FPL26_REAL_DCP"])
        vivado_executable = os.environ.get("FPL26_VIVADO_EXECUTABLE", "vivado")
        artifact_dir = repo_root() / "tests" / "integration" / "work" / "vivado_real_p5_physopt"
        shutil.rmtree(artifact_dir, ignore_errors=True)
        artifact_dir.mkdir(parents=True)
        scratch_dcp = artifact_dir / "scratch_physopt_runtime.dcp"
        shutil.copyfile(source_dcp, scratch_dcp)
        self.assertTrue(scratch_dcp.is_file(), scratch_dcp)

        session = VivadoSession(
            executable=vivado_executable,
            command_timeout_sec=900,
            startup_timeout_sec=300,
        )
        with session:
            session.open_checkpoint(scratch_dcp)
            metrics = session.query_contest_clock(os.environ.get("FPL26_CONTEST_CLOCK", "clk_fpl26contest"))
            session.run_physopt_preset(
                preset_name="physopt.runtime",
                physopt_mode="scoped_routing_opt",
                path_group=metrics.path_group or metrics.clock_name,
                timeout_sec=900,
            )
            session.save_checkpoint(scratch_dcp)
            session.open_checkpoint(scratch_dcp)
            gate = session.run_fast_gate()

        self.assertTrue(scratch_dcp.is_file(), scratch_dcp)
        self.assertIsInstance(gate.route_ok, bool)
        self.assertIsInstance(gate.hold_ok, bool)
        self.assertIsInstance(gate.pulse_width_ok, bool)

    @unittest.skipUnless(
        os.environ.get("FPL26_REAL_DCP") and os.environ.get("FPL26_REAL_P5_REROUTE_SMOKE"),
        "Set FPL26_REAL_DCP and FPL26_REAL_P5_REROUTE_SMOKE=1 to run the mutating P5 reroute smoke.",
    )
    def test_p5_reroute_hot_branch_smoke_on_scratch_copy(self) -> None:
        source_dcp = Path(os.environ["FPL26_REAL_DCP"])
        clock_name = os.environ.get("FPL26_CONTEST_CLOCK", "clk_fpl26contest")
        vivado_executable = os.environ.get("FPL26_VIVADO_EXECUTABLE", "vivado")
        artifact_dir = repo_root() / "tests" / "integration" / "work" / "vivado_real_p5_reroute"
        shutil.rmtree(artifact_dir, ignore_errors=True)
        artifact_dir.mkdir(parents=True)
        scratch_dcp = artifact_dir / "scratch_reroute_hot_branch.dcp"
        shutil.copyfile(source_dcp, scratch_dcp)
        self.assertTrue(scratch_dcp.is_file(), scratch_dcp)

        session = VivadoSession(
            executable=vivado_executable,
            command_timeout_sec=900,
            startup_timeout_sec=300,
        )
        with session:
            session.open_checkpoint(scratch_dcp)
            paths = session.query_contest_critical_paths(clock_name, 5)
            try:
                plan = plan_selective_reroute_scope(
                    action_id=ActionId.REROUTE_HOT_BRANCH.value,
                    params={"max_nets": 1, "max_pins": 4, "route_mode": "pin_auto_delay"},
                    estimated_runtime_sec=900,
                    preset_ref=ActionId.REROUTE_HOT_BRANCH.value,
                    critical_paths=paths,
                )
            except ValueError as exc:
                self.skipTest(f"No bounded reroute scope available: {exc}")
            session.run_route_preset(
                preset_name=ActionId.REROUTE_HOT_BRANCH.value,
                route_mode=plan.normalized_params.route_mode,
                net_names=plan.net_names,
                pin_names=plan.pin_names,
                route_directive=plan.normalized_params.route_directive,
                timeout_sec=900,
            )
            session.save_checkpoint(scratch_dcp)
            gate = session.run_fast_gate()

        self.assertTrue(scratch_dcp.is_file(), scratch_dcp)
        self.assertGreater(len(plan.net_names) + len(plan.pin_names), 0)
        self.assertIsInstance(gate.route_ok, bool)
        self.assertIsInstance(gate.hold_ok, bool)
        self.assertIsInstance(gate.pulse_width_ok, bool)


if __name__ == "__main__":
    unittest.main()

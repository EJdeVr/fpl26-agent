from __future__ import annotations

import os
import shutil
import unittest
import uuid
from pathlib import Path

from fpl26_agent.config import repo_root
from fpl26_agent.policy.action_catalog import ActionCatalogEntry, ImplementationStatus
from fpl26_agent.recipes.base import RecipeExecutionRequest
from fpl26_agent.recipes.selective_reroute import (
    AMBIGUOUS_REROUTE_SCOPE,
    CLOCK_OR_STATIC_REROUTE_SCOPE,
    DAMAGE_MODE_BRANCH_SUBTREE,
    EMPTY_REROUTE_SCOPE,
    FIXED_ROUTE_REROUTE_SCOPE,
    REPAIR_MODE_AUTO,
    SITE_LOCAL_REROUTE_SCOPE,
    UNRESOLVED_REROUTE_SCOPE,
    SelectiveRerouteRecipe,
)
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import ActionId, EquivalenceMode
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint
from fpl26_agent.validation.equivalence import build_logical_fingerprint
from tests.integration.test_rw_worker_lifecycle import (
    REPO_ROOT,
    compile_worker,
    find_rapidwright_jar,
)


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
        if shutil.which("javac") is None or shutil.which("java") is None:
            self.skipTest("Java toolchain not available")
        artifact_dir = repo_root() / "tests" / "integration" / "work" / "vivado_real_p5_reroute"
        shutil.rmtree(artifact_dir, ignore_errors=True)
        artifact_dir.mkdir(parents=True)
        classes_dir = artifact_dir / "classes"
        worker_home = artifact_dir / "rw_home"
        working_dcp = artifact_dir / "working_best_0.dcp"
        candidate_dcp = artifact_dir / "scratch_reroute_hot_branch.dcp"
        shutil.copyfile(source_dcp, working_dcp)
        self.assertTrue(working_dcp.is_file(), working_dcp)
        compile_worker(classes_dir)

        session = VivadoSession(
            executable=vivado_executable,
            command_timeout_sec=900,
            startup_timeout_sec=300,
        )
        rw_worker = RwWorkerClient(
            classpath=[classes_dir, find_rapidwright_jar()],
            jvm_args=[f"-Duser.home={worker_home.as_posix()}"],
            env={"APPDATA": str(worker_home), "LOCALAPPDATA": str(worker_home)},
            startup_timeout_sec=30,
            request_timeout_sec=60,
            checkpoint_timeout_sec=900,
            project_root=REPO_ROOT,
        )
        with session, rw_worker:
            session.open_checkpoint(working_dcp)
            rw_worker.reload_from(working_dcp)
            paths = session.query_contest_critical_paths(clock_name, 5)
            result = SelectiveRerouteRecipe().execute(
                RecipeExecutionRequest(
                    candidate_id=f"real_reroute_{uuid.uuid4().hex}",
                    iteration=1,
                    catalog_entry=_reroute_entry(timeout_sec=900),
                    snapshot=object(),
                    scratch_checkpoint_path=candidate_dcp,
                    contest_clock=clock_name,
                    vivado_session=session,
                    rw_worker=rw_worker,
                    critical_paths=tuple(paths),
                    open_checkpoint_before_execution=False,
                    source_checkpoint_identity=fingerprint_checkpoint(working_dcp),
                )
            )
            if not result.mutated:
                if result.failure_reason_code in _NO_SAFE_REROUTE_SCOPE_REASONS:
                    self.skipTest(
                        f"No bounded hybrid reroute scope available: {result.failure_reason_code}"
                    )
                self.fail(f"Hybrid reroute smoke failed: {result.failure_reason_code}")
            gate = session.run_fast_gate()

        self.assertTrue(candidate_dcp.is_file(), candidate_dcp)
        self.assertIsInstance(gate.route_ok, bool)
        self.assertIsInstance(gate.hold_ok, bool)
        self.assertIsInstance(gate.pulse_width_ok, bool)


_NO_SAFE_REROUTE_SCOPE_REASONS = {
    EMPTY_REROUTE_SCOPE,
    UNRESOLVED_REROUTE_SCOPE,
    AMBIGUOUS_REROUTE_SCOPE,
    CLOCK_OR_STATIC_REROUTE_SCOPE,
    FIXED_ROUTE_REROUTE_SCOPE,
    SITE_LOCAL_REROUTE_SCOPE,
}


def _reroute_entry(*, timeout_sec: int) -> ActionCatalogEntry:
    return ActionCatalogEntry(
        action_id=ActionId.REROUTE_HOT_BRANCH.value,
        params={
            "max_branches": 1,
            "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE,
            "repair_mode": REPAIR_MODE_AUTO,
        },
        estimated_runtime_sec=timeout_sec,
        estimated_risk="medium",
        required_equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        implementation_phase=5,
        implementation_status=ImplementationStatus.IMPLEMENTED,
        preset_ref=ActionId.REROUTE_HOT_BRANCH.value,
    )


if __name__ == "__main__":
    unittest.main()

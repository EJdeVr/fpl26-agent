from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from fpl26_agent.sessions.vivado_session import (
    TclRunResult,
    VivadoSession,
    VivadoSessionError,
    resolve_executable,
    tcl_list_word,
    tcl_word,
)


class VivadoSessionTests(unittest.TestCase):
    def test_tcl_word_quotes_paths_with_forward_slashes(self) -> None:
        quoted = tcl_word(Path("somewhere") / "design.dcp")
        self.assertTrue(quoted.startswith("{"))
        self.assertTrue(quoted.endswith("}"))
        self.assertIn("design.dcp", quoted)
        self.assertNotIn("\\", quoted)

    def test_tcl_word_quotes_safe_paths_with_spaces(self) -> None:
        self.assertEqual(tcl_word("dir with spaces/design.dcp"), "{dir with spaces/design.dcp}")

    def test_tcl_word_rejects_unsafe_closing_brace(self) -> None:
        with self.assertRaises(ValueError):
            tcl_word("bad}path")

    def test_tcl_word_rejects_unsafe_opening_brace(self) -> None:
        with self.assertRaises(ValueError):
            tcl_word("bad{path")

    def test_tcl_list_word_quotes_each_value(self) -> None:
        self.assertEqual(tcl_list_word(("net one", "net/two")), "[list {net one} {net/two}]")

    def test_query_contest_clock_sources_helper_and_parses_output(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_CONTEST_CLOCK schema_version=1 clock_name=clk "
            "period_ns=4.000000 wns_ns=-0.250000 fmax_mhz=235.294118 path_group=clk"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            metrics = session.query_contest_clock("clk")

        script = run.call_args.args[0]
        self.assertIn("contest_clock.tcl", script)
        self.assertIn("fpl26_query_contest_clock", script)
        self.assertEqual(metrics.clock_name, "clk")

    def test_query_contest_clock_and_paths_uses_one_combined_helper(self) -> None:
        session = VivadoSession()
        sample = "\n".join(
            [
                "FPL26_CONTEST_CLOCK schema_version=1 clock_name=clk "
                "period_ns=4.000000 wns_ns=-0.250000 fmax_mhz=235.294118 path_group=clk",
                "FPL26_CONTEST_PATH schema_version=1 index=1 slack_ns=-0.250000 "
                "requirement_ns=4.000000 datapath_delay_ns=4.250000 "
                "net_delay_ns=2.000000 logic_delay_ns=2.250000 logic_levels=3 "
                "group=clk startpoint_pin=a/C endpoint_pin=b/D pins=a/Q|b/D "
                "cells=a|b nets=a_to_b net_source_pins=a/Q net_sink_pins=b/D",
            ]
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            metrics, paths = session.query_contest_clock_and_critical_paths("clk", 20)

        script = run.call_args.args[0]
        self.assertIn("contest_clock.tcl", script)
        self.assertIn("fpl26_query_contest_clock_and_critical_paths", script)
        self.assertNotIn("fpl26_query_contest_clock {clk}", script)
        self.assertEqual(metrics.clock_name, "clk")
        self.assertEqual(paths[0].net_source_pins, ("a/Q",))

    def test_fast_gate_sources_helper_and_parses_output(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_FAST_GATE schema_version=1 route_ok=1 hold_ok=1 "
            "pulse_width_ok=1 hold_wns_ns=0.010 pulse_width_violations=0"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            result = session.run_fast_gate()

        self.assertIn("fast_gate.tcl", run.call_args.args[0])
        self.assertTrue(result.ok)

    def test_save_checkpoint_uses_verified_write_checkpoint_command(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_CHECKPOINT schema_version=1 status=ok "
            "operation=write_checkpoint path={scratch_1.dcp}"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            session.save_checkpoint("scratch_1.dcp")

        script = run.call_args.args[0]
        self.assertIn("FPL26_CHECKPOINT_ERROR", script)
        self.assertIn("write_checkpoint -force", script)
        self.assertNotIn("save_checkpoint", script)

    def test_open_checkpoint_raises_on_error_record(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_CHECKPOINT_ERROR schema_version=1 status=error "
            "operation=open_checkpoint path={missing.dcp} message={bad path}"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            with self.assertRaisesRegex(VivadoSessionError, "open_checkpoint"):
                session.open_checkpoint("missing.dcp")

    def test_open_checkpoint_closes_existing_design_before_opening_requested_path(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_CHECKPOINT schema_version=1 status=ok "
            "operation=open_checkpoint step=complete path=design.dcp"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            session.open_checkpoint("design.dcp")

        script = run.call_args.args[0]
        current_index = script.index("current_design")
        close_index = script.index("close_design")
        open_index = script.index("catch {open_checkpoint")
        self.assertLess(current_index, close_index)
        self.assertLess(close_index, open_index)

    def test_open_checkpoint_raises_on_close_design_error_record(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_CHECKPOINT_ERROR schema_version=1 status=error "
            "operation=open_checkpoint step=close_design path=design.dcp "
            "message=close_failed"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            with self.assertRaisesRegex(VivadoSessionError, "close_design"):
                session.open_checkpoint("design.dcp")

    def test_save_checkpoint_raises_on_error_record(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_CHECKPOINT_ERROR schema_version=1 status=error "
            "operation=write_checkpoint path={scratch.dcp} message={cannot write}"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            with self.assertRaisesRegex(VivadoSessionError, "write_checkpoint"):
                session.save_checkpoint("scratch.dcp")

    def test_checkpoint_wrapper_raises_without_success_record(self) -> None:
        session = VivadoSession()
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult("INFO only")):
            with self.assertRaisesRegex(VivadoSessionError, "success record"):
                session.open_checkpoint("design.dcp")

    def test_checkpoint_status_records_do_not_embed_untrusted_paths_in_puts_strings(self) -> None:
        session = VivadoSession()
        path = 'dir with spaces/$bad [exec whoami] "quoted" \\ tail.dcp'
        open_sample = (
            "FPL26_CHECKPOINT schema_version=1 status=ok "
            "operation=open_checkpoint path=encoded"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(open_sample)) as run:
            session.open_checkpoint(path)

        open_script = run.call_args.args[0]
        save_sample = (
            "FPL26_CHECKPOINT schema_version=1 status=ok "
            "operation=write_checkpoint path=encoded"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(save_sample)) as run:
            session.save_checkpoint(path)

        save_script = run.call_args.args[0]
        for script in (open_script, save_script):
            self.assertIn("fpl26_status_value", script)
            self.assertIn("fpl26_put_record FPL26_CHECKPOINT", script)
            self.assertNotIn('puts "FPL26_CHECKPOINT', script)
            self.assertNotIn("string map", script)
            for line in script.splitlines():
                if line.lstrip().startswith("puts "):
                    self.assertNotIn(path, line)

    def test_logical_edif_status_records_do_not_embed_untrusted_paths_in_puts_strings(self) -> None:
        session = VivadoSession()
        checkpoint = 'input $bad [exec whoami] "quoted".dcp'
        edif = 'out $bad [exec whoami] "quoted".edn'
        sample = (
            "FPL26_LOGICAL_EDIF schema_version=1 status=ok "
            "step=complete checkpoint=encoded edif=encoded"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            session.write_logical_edif(checkpoint, edif)

        script = run.call_args.args[0]
        self.assertIn("fpl26_status_value", script)
        self.assertIn("fpl26_put_record FPL26_LOGICAL_EDIF", script)
        self.assertNotIn('puts "FPL26_LOGICAL_EDIF', script)
        self.assertNotIn("string map", script)
        for line in script.splitlines():
            if line.lstrip().startswith("puts "):
                self.assertNotIn(checkpoint, line)
                self.assertNotIn(edif, line)

    def test_current_edif_status_records_do_not_embed_untrusted_paths_in_puts_strings(self) -> None:
        session = VivadoSession()
        edif = 'out $bad [exec whoami] "quoted".edn'
        sample = (
            "FPL26_LOGICAL_EDIF_CURRENT schema_version=1 status=ok "
            "step=complete edif=encoded"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            session.write_logical_edif_current(edif)

        script = run.call_args.args[0]
        self.assertIn("fpl26_status_value", script)
        self.assertIn("fpl26_put_record FPL26_LOGICAL_EDIF_CURRENT", script)
        self.assertNotIn('puts "FPL26_LOGICAL_EDIF_CURRENT', script)
        self.assertNotIn("string map", script)
        for line in script.splitlines():
            if line.lstrip().startswith("puts "):
                self.assertNotIn(edif, line)

    def test_physopt_preset_sources_helper_and_uses_explicit_timeout(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_PHYSOPT_PRESET schema_version=1 status=ok "
            "preset=physopt.explore physopt_mode=scoped_placement_routing_opt "
            "path_group=clk options=-placement_opt|-routing_opt|-path_groups|clk"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            result = session.run_physopt_preset(
                preset_name="physopt.explore",
                physopt_mode="scoped_placement_routing_opt",
                path_group="clk",
                timeout_sec=420,
            )

        script = run.call_args.args[0]
        self.assertIn("physopt_presets.tcl", script)
        self.assertIn(
            "fpl26_physopt_preset {physopt.explore} {scoped_placement_routing_opt} {clk}",
            script,
        )
        self.assertEqual(run.call_args.kwargs["timeout_sec"], 420)
        self.assertEqual(result.stdout, sample)

    def test_physopt_preset_raises_on_error_record(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_PHYSOPT_PRESET_ERROR schema_version=1 status=error "
            "preset=physopt.runtime physopt_mode=scoped_placement_routing_opt "
            "path_group=clk reason=invalid_physopt_mode message={bad}"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            with self.assertRaisesRegex(VivadoSessionError, "invalid_physopt_mode"):
                session.run_physopt_preset(
                    preset_name="physopt.runtime",
                    physopt_mode="scoped_placement_routing_opt",
                    path_group="clk",
                    timeout_sec=180,
                )

    def test_physopt_preset_raises_without_success_record(self) -> None:
        session = VivadoSession()
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult("INFO only")):
            with self.assertRaisesRegex(VivadoSessionError, "success record"):
                session.run_physopt_preset(
                    preset_name="physopt.runtime",
                    physopt_mode="scoped_routing_opt",
                    path_group="clk",
                    timeout_sec=180,
                )

    def test_route_preset_sources_helper_and_uses_explicit_timeout(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_ROUTE_PRESET schema_version=1 status=ok "
            "preset=reroute.hot_branch route_mode=pin_auto_delay route_directive=Default "
            "net_count=0 pin_count=2 nets= pins=u1/I|u2/I "
            "steps=unroute_selected_pins|route_selected_pins_auto_delay"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            result = session.run_route_preset(
                preset_name="reroute.hot_branch",
                route_mode="pin_auto_delay",
                pin_names=("u1/I", "u2/I"),
                route_directive="Default",
                timeout_sec=240,
            )

        script = run.call_args.args[0]
        self.assertIn("route_presets.tcl", script)
        self.assertIn(
            "fpl26_route_preset {reroute.hot_branch} {pin_auto_delay} [list ] [list {u1/I} {u2/I}] {Default}",
            script,
        )
        self.assertEqual(run.call_args.kwargs["timeout_sec"], 240)
        self.assertEqual(result.stdout, sample)

    def test_route_preset_raises_on_error_record(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_ROUTE_PRESET_ERROR schema_version=1 status=error "
            "preset=reroute.hot_branch route_mode=targeted reason=unresolved_net message=bad"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            with self.assertRaisesRegex(VivadoSessionError, "unresolved_net"):
                session.run_route_preset(
                    preset_name="reroute.hot_branch",
                    route_mode="pin_auto_delay",
                    net_names=("missing",),
                    timeout_sec=240,
                )

    def test_route_preset_raises_without_success_record(self) -> None:
        session = VivadoSession()
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult("INFO only")):
            with self.assertRaisesRegex(VivadoSessionError, "success record"):
                session.run_route_preset(
                    preset_name="reroute.hot_branch",
                    route_mode="pin_auto_delay",
                    pin_names=("u1/I",),
                    timeout_sec=240,
                )

    def test_write_logical_edif_uses_bounded_checked_export_script(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_LOGICAL_EDIF schema_version=1 status=ok "
            "step=complete checkpoint={in.dcp} edif={out.edn}"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            result = session.write_logical_edif("in.dcp", "out.edn")

        script = run.call_args.args[0]
        self.assertIn("close_design", script)
        self.assertIn("open_checkpoint", script)
        self.assertIn("write_edif -force -security_mode all", script)
        self.assertIn("FPL26_LOGICAL_EDIF_ERROR", script)
        self.assertEqual(result.stdout, sample)

    def test_write_logical_edif_raises_on_export_error_record(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_LOGICAL_EDIF_ERROR schema_version=1 status=error "
            "step=write_edif message=failed"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            with self.assertRaisesRegex(VivadoSessionError, "write_edif"):
                session.write_logical_edif("in.dcp", "out.edn")

    def test_write_logical_edif_raises_without_success_record(self) -> None:
        session = VivadoSession()
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult("INFO only")):
            with self.assertRaisesRegex(VivadoSessionError, "success record"):
                session.write_logical_edif("in.dcp", "out.edn")

    def test_write_logical_edif_does_not_accept_echoed_success_string(self) -> None:
        session = VivadoSession()
        echoed_script = (
            '  puts "FPL26_LOGICAL_EDIF schema_version=1 status=ok '
            'step=complete checkpoint={in.dcp} edif={out.edn}"'
        )
        with mock.patch.object(
            session,
            "run_tcl",
            return_value=TclRunResult(echoed_script),
        ):
            with self.assertRaisesRegex(VivadoSessionError, "success record"):
                session.write_logical_edif("in.dcp", "out.edn")

    def test_write_logical_edif_current_exports_without_reopening_checkpoint(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_LOGICAL_EDIF_CURRENT schema_version=1 status=ok "
            "step=complete edif={out.edn}"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            result = session.write_logical_edif_current("out.edn")

        script = run.call_args.args[0]
        self.assertIn("current_design", script)
        self.assertIn("write_edif -force -security_mode all", script)
        self.assertIn("FPL26_LOGICAL_EDIF_CURRENT_ERROR", script)
        self.assertNotIn("open_checkpoint", script)
        self.assertNotIn("close_design", script)
        self.assertEqual(result.stdout, sample)

    def test_write_logical_edif_current_raises_on_error_record(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_LOGICAL_EDIF_CURRENT_ERROR schema_version=1 status=error "
            "step=current_design message={no current design}"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            with self.assertRaisesRegex(VivadoSessionError, "current_design"):
                session.write_logical_edif_current("out.edn")

    def test_write_logical_edif_current_raises_without_success_record(self) -> None:
        session = VivadoSession()
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult("INFO only")):
            with self.assertRaisesRegex(VivadoSessionError, "success record"):
                session.write_logical_edif_current("out.edn")

    def test_write_logical_edif_current_does_not_accept_echoed_success_string(self) -> None:
        session = VivadoSession()
        echoed_script = (
            '  puts "FPL26_LOGICAL_EDIF_CURRENT schema_version=1 status=ok '
            'step=complete edif={out.edn}"'
        )
        with mock.patch.object(
            session,
            "run_tcl",
            return_value=TclRunResult(echoed_script),
        ):
            with self.assertRaisesRegex(VivadoSessionError, "success record"):
                session.write_logical_edif_current("out.edn")

    def test_resolve_executable_uses_path_lookup(self) -> None:
        with mock.patch(
            "fpl26_agent.sessions.vivado_session.shutil.which",
            return_value=r"C:\Xilinx\2025.1\Vivado\bin\vivado.bat",
        ):
            self.assertEqual(
                resolve_executable("vivado"),
                r"C:\Xilinx\2025.1\Vivado\bin\vivado.bat",
            )


if __name__ == "__main__":
    unittest.main()

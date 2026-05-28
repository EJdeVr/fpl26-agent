from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from fpl26_agent.sessions.vivado_session import (
    TclRunResult,
    VivadoSession,
    VivadoSessionError,
    parse_thread_budget_output,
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

    def test_query_contest_clock_paths_and_diversity_parses_structured_evidence(self) -> None:
        session = VivadoSession()
        sample = "\n".join(
            [
                "FPL26_CONTEST_CLOCK schema_version=1 clock_name=clk "
                "period_ns=4.000000 wns_ns=-0.250000 fmax_mhz=235.294118 path_group=clk",
                "FPL26_CONTEST_DIVERSE_PATHS schema_version=3 requested=20 raw_limit=20 "
                "nworst_limit=8 raw_seed_count=20 mandatory_count=1 seed_count=8 "
                "family_count=2 family_pin_count=5 family_path_query_limit=10 "
                "family_path_query_count=5 combined_candidate_count=26 emitted_count=9 "
                "duplicate_skipped_count=17 duplicate_group_count=1 max_duplicate_group_size=4 "
                "dominant_duplicate_startpoint=a/C dominant_duplicate_endpoint=b/D "
                "dominant_duplicate_first_branch=n|a/Q|b/D "
                "dominant_duplicate_slack_min_ns=-0.250000 "
                "dominant_duplicate_slack_max_ns=-0.200000 sort_by_group=1 "
                "family_sampled_large=0 family_skipped_unresolved=0 family_max_pins=40 "
                "large_family_sample_limit=10 policy=start_endpoint_first_branch_v4",
                "FPL26_CONTEST_PATH schema_version=1 index=1 slack_ns=-0.250000 "
                "requirement_ns=4.000000 datapath_delay_ns=4.250000 "
                "net_delay_ns=2.000000 logic_delay_ns=2.250000 logic_levels=3 "
                "group=clk startpoint_pin=a/C endpoint_pin=b/D pins=a/Q|b/D "
                "cells=a|b nets=a_to_b net_source_pins=a/Q net_sink_pins=b/D",
            ]
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            metrics, paths, diversity = session.query_contest_clock_critical_paths_and_diversity(
                "clk",
                20,
            )

        script = run.call_args.args[0]
        self.assertIn("fpl26_query_contest_clock_and_critical_paths", script)
        self.assertEqual(metrics.clock_name, "clk")
        self.assertEqual(paths[0].path_index, 1)
        self.assertIsNotNone(diversity)
        assert diversity is not None
        self.assertEqual(diversity.requested, 20)
        self.assertEqual(diversity.family_path_query_count, 5)
        self.assertEqual(diversity.dominant_duplicate_first_branch, ("n", "a/Q", "b/D"))

    def test_query_contest_critical_paths_with_diversity_keeps_old_path_method_compatible(self) -> None:
        session = VivadoSession()
        sample = "\n".join(
            [
                "FPL26_CONTEST_DIVERSE_PATHS schema_version=3 requested=5 raw_limit=5 "
                "nworst_limit=5 raw_seed_count=5 mandatory_count=0 seed_count=5 "
                "family_count=0 family_pin_count=0 family_path_query_limit=5 "
                "family_path_query_count=0 combined_candidate_count=5 emitted_count=1 "
                "duplicate_skipped_count=4 duplicate_group_count=0 max_duplicate_group_size=0 "
                "dominant_duplicate_startpoint=- dominant_duplicate_endpoint=- "
                "dominant_duplicate_first_branch=- dominant_duplicate_slack_min_ns=0.000000 "
                "dominant_duplicate_slack_max_ns=0.000000 sort_by_group=0 "
                "family_sampled_large=0 family_skipped_unresolved=0 family_max_pins=10 "
                "large_family_sample_limit=5 policy=start_endpoint_first_branch_v4",
                "FPL26_CONTEST_PATH schema_version=1 index=1 slack_ns=-0.250000 "
                "requirement_ns=4.000000 datapath_delay_ns=4.250000 "
                "net_delay_ns=2.000000 logic_delay_ns=2.250000 logic_levels=3 "
                "group=clk startpoint_pin=a/C endpoint_pin=b/D pins=a/Q|b/D "
                "cells=a|b nets=a_to_b net_source_pins=a/Q net_sink_pins=b/D",
            ]
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            paths = session.query_contest_critical_paths("clk", 5)
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            paths_with_evidence, diversity = session.query_contest_critical_paths_with_diversity(
                "clk",
                5,
            )

        self.assertEqual(paths[0].path_index, 1)
        self.assertEqual(paths_with_evidence[0].path_index, 1)
        self.assertIsNotNone(diversity)
        assert diversity is not None
        self.assertEqual(diversity.duplicate_group_count, 0)
        self.assertIsNone(diversity.dominant_duplicate_startpoint)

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

    def test_configure_thread_budget_sets_param_and_parses_actual(self) -> None:
        session = VivadoSession()
        sample = "FPL26_VIVADO_THREADS schema_version=1 status=ok requested=6 actual=6"
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            budget = session.configure_thread_budget(6)

        script = run.call_args.args[0]
        self.assertIn("set_param general.maxThreads", script)
        self.assertIn("get_param general.maxThreads", script)
        self.assertIn("FPL26_VIVADO_THREADS", script)
        self.assertEqual(run.call_args.kwargs["timeout_sec"], session.startup_timeout_sec)
        self.assertEqual(budget.requested, 6)
        self.assertEqual(budget.actual, 6)

    def test_configure_thread_budget_raises_on_error_record(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_VIVADO_THREADS_ERROR schema_version=1 status=error "
            "requested=6 actual= message=bad"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            with self.assertRaisesRegex(VivadoSessionError, "thread budget"):
                session.configure_thread_budget(6)

    def test_parse_thread_budget_rejects_missing_success_record(self) -> None:
        with self.assertRaisesRegex(VivadoSessionError, "success record"):
            parse_thread_budget_output("INFO only")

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
        self.assertIn("write_edif -force", script)
        self.assertIn("set fpl26_checkpoint_edif", script)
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

    def test_run_physopt_design_supports_global_directive_without_path_groups(self) -> None:
        session = VivadoSession()
        sample = "\n".join(
            [
                "FPL26_CANDIDATE_PHYSOPT_GLOBAL_TIMING schema_version=1 status=ok "
                "label=before setup_wns_ns=-0.200000 setup_tns_ns=-2.000000 "
                "report_file=before.rpt",
                "FPL26_CANDIDATE_PHYSOPT_GLOBAL_TIMING schema_version=1 status=ok "
                "label=after setup_wns_ns=-0.100000 setup_tns_ns=-1.000000 "
                "report_file=after.rpt",
                "FPL26_CANDIDATE_PHYSOPT schema_version=1 status=ok "
                "preset=physopt.routing_opt physopt_directive=routing_opt "
                "physopt_mode=routing_opt target_candidate_group_ids= "
                "path_group_names= physopt_command={phys_opt_design -routing_opt} "
                "cleanup_succeeded=true",
            ]
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            result = session.run_physopt_design(
                preset_name="physopt.routing_opt",
                physopt_directive="routing_opt",
                physopt_mode="routing_opt",
                physopt_options=("-routing_opt",),
                path_group_names=(),
                target_candidate_group_ids=(),
                group_path_commands=(),
                cleanup_group_path_commands=(),
                report_dir="reports",
                timeout_sec=180,
            )

        script = run.call_args.args[0]
        self.assertIn("set fpl26_physopt_options [list {-routing_opt}]", script)
        self.assertNotIn("-path_groups $fpl26_candidate_physopt_path_groups", script)
        self.assertEqual(result.physopt_command, "phys_opt_design -routing_opt")
        self.assertEqual(result.path_group_names, ())
        self.assertEqual(result.local_timing, ())

    def test_run_physopt_design_supports_existing_vivado_path_groups(self) -> None:
        session = VivadoSession()
        sample = "\n".join(
            [
                "FPL26_CANDIDATE_PHYSOPT_GLOBAL_TIMING schema_version=1 status=ok "
                "label=before setup_wns_ns=-0.200000 setup_tns_ns=-2.000000 "
                "report_file=before.rpt",
                "FPL26_CANDIDATE_PHYSOPT_GLOBAL_TIMING schema_version=1 status=ok "
                "label=after setup_wns_ns=-0.100000 setup_tns_ns=-1.000000 "
                "report_file=after.rpt",
                "FPL26_CANDIDATE_PHYSOPT schema_version=1 status=ok "
                "preset=physopt.hold_fix physopt_directive=hold_fix "
                "physopt_mode=hold_fix target_candidate_group_ids= "
                "path_group_names=pg_a|pg_b "
                "physopt_command={phys_opt_design -hold_fix -path_groups {pg_a pg_b}} "
                "cleanup_succeeded=true",
            ]
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            result = session.run_physopt_design(
                preset_name="physopt.hold_fix",
                physopt_directive="hold_fix",
                physopt_mode="hold_fix",
                physopt_options=("-hold_fix",),
                path_group_names=("pg_a", "pg_b"),
                target_candidate_group_ids=(),
                group_path_commands=(),
                cleanup_group_path_commands=(),
                report_dir="reports",
                timeout_sec=180,
            )

        script = run.call_args.args[0]
        self.assertIn(
            "set fpl26_physopt_options [list {-hold_fix} -path_groups $fpl26_candidate_physopt_path_groups]",
            script,
        )
        self.assertIn("format {phys_opt_design -hold_fix -path_groups {%s}}", script)
        self.assertEqual(
            result.physopt_command,
            "phys_opt_design -hold_fix -path_groups {pg_a pg_b}",
        )
        self.assertEqual(result.path_group_names, ("pg_a", "pg_b"))
        self.assertEqual(result.local_timing, ())

    def test_run_physopt_design_allows_generated_name_distinct_from_candidate_id(self) -> None:
        session = VivadoSession()
        sample = "\n".join(
            [
                "FPL26_CANDIDATE_PHYSOPT_GLOBAL_TIMING schema_version=1 status=ok "
                "label=before setup_wns_ns=-0.200000 setup_tns_ns=-2.000000 "
                "report_file=before.rpt",
                "FPL26_CANDIDATE_PHYSOPT_LOCAL_TIMING schema_version=1 status=ok "
                "label=before candidate_group_id=pg_1234567890 "
                "worst_slack_ns=-0.200000 path_count=2 report_file=local_before.rpt",
                "FPL26_CANDIDATE_PHYSOPT_LOCAL_TIMING schema_version=1 status=ok "
                "label=after candidate_group_id=pg_1234567890 "
                "worst_slack_ns=-0.100000 path_count=2 report_file=local_after.rpt",
                "FPL26_CANDIDATE_PHYSOPT_GLOBAL_TIMING schema_version=1 status=ok "
                "label=after setup_wns_ns=-0.100000 setup_tns_ns=-1.000000 "
                "report_file=after.rpt",
                "FPL26_CANDIDATE_PHYSOPT schema_version=1 status=ok "
                "preset=physopt.runtime physopt_directive=routing_opt "
                "physopt_mode=scoped_routing_opt "
                "target_candidate_group_ids=pg_1234567890 "
                "path_group_names=PG_AUTO_0 "
                "physopt_command={phys_opt_design -routing_opt -path_groups {PG_AUTO_0}} "
                "cleanup_succeeded=true",
            ]
        )
        create_tcl = (
            "set PG_AUTO_0_FROM [get_pins -quiet [list {top/src_reg/C}]]\n"
            "set PG_AUTO_0_TO [get_pins -quiet [list {top/dst_reg/D}]]\n"
            "set PG_AUTO_0_THROUGH [get_nets -quiet [list {top/net0}]]\n"
            "group_path -name {PG_AUTO_0} \\\n"
            "  -from    ${PG_AUTO_0_FROM} \\\n"
            "  -through ${PG_AUTO_0_THROUGH} \\\n"
            "  -to      ${PG_AUTO_0_TO}"
        )
        cleanup_tcl = (
            "group_path -default \\\n"
            "  -from ${PG_AUTO_0_FROM} \\\n"
            "  -through ${PG_AUTO_0_THROUGH} \\\n"
            "  -to   ${PG_AUTO_0_TO}"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            result = session.run_physopt_design(
                preset_name="physopt.runtime",
                physopt_directive="routing_opt",
                physopt_mode="scoped_routing_opt",
                physopt_options=("-routing_opt",),
                path_group_names=("PG_AUTO_0",),
                target_candidate_group_ids=("pg_1234567890",),
                group_path_commands=(create_tcl,),
                cleanup_group_path_commands=(cleanup_tcl,),
                report_dir="reports",
                timeout_sec=180,
            )

        script = run.call_args.args[0]
        self.assertIn(
            "fpl26_candidate_physopt_emit_local_timing {before} "
            "{pg_1234567890} {PG_AUTO_0}",
            script,
        )
        self.assertIn("set fpl26_candidate_physopt_path_groups [list {PG_AUTO_0}]", script)
        self.assertEqual(result.target_candidate_group_ids, ("pg_1234567890",))
        self.assertEqual(result.path_group_names, ("PG_AUTO_0",))
        self.assertEqual(result.local_timing[0].candidate_group_id, "pg_1234567890")

    def test_route_repair_sources_helper_and_uses_explicit_timeout(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_ROUTE_REPAIR schema_version=1 status=ok "
            "repair_mode=targeted_nets_auto_delay net_count=1 pin_count=0 nets=n1 pins= "
            "command=route_design%20-nets%20%3Cresolved_nets%3E%20-auto_delay "
            "route_status=placed_fully|1|routed_fully|1|partially_routed|0|errors_in_routes|0"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            result = session.run_route_repair(
                repair_mode="targeted_nets_auto_delay",
                net_names=("n1",),
                timeout_sec=240,
            )

        script = run.call_args.args[0]
        self.assertIn("route_repair.tcl", script)
        self.assertIn(
            "fpl26_route_repair {targeted_nets_auto_delay} [list {n1}] [list ]",
            script,
        )
        self.assertEqual(run.call_args.kwargs["timeout_sec"], 240)
        self.assertEqual(result.stdout, sample)

    def test_route_repair_raises_on_error_record(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_ROUTE_REPAIR_ERROR schema_version=1 status=error "
            "repair_mode=targeted_nets_delay reason=unresolved_net_exact message=bad"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            with self.assertRaisesRegex(VivadoSessionError, "unresolved_net_exact"):
                session.run_route_repair(
                    repair_mode="targeted_nets_delay",
                    net_names=("missing",),
                    timeout_sec=240,
                )

    def test_route_repair_raises_without_success_record(self) -> None:
        session = VivadoSession()
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult("INFO only")):
            with self.assertRaisesRegex(VivadoSessionError, "success record"):
                session.run_route_repair(
                    repair_mode="targeted_nets_auto_delay",
                    net_names=("n1",),
                    timeout_sec=240,
                )

    def test_sync_replica_placements_sets_loc_bel_and_uses_checked_records(self) -> None:
        session = VivadoSession()
        sample = "\n".join(
            [
                "FPL26_REPLICA_PLACEMENT schema_version=1 status=ok "
                "cell=top/u_clone site=SLICE_X1Y2 bel=AFF "
                "before_status=UNPLACED before_loc= before_bel= "
                "after_status=FIXED after_loc=SLICE_X1Y2 after_bel=SLICEL.AFF",
                "FPL26_REPLICA_PLACEMENTS schema_version=1 status=ok count=1",
            ]
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            evidence = session.sync_replica_placements(
                (
                    {
                        "replica_cell": "top/u_clone",
                        "actual_site": "SLICE_X1Y2",
                        "actual_bel": "AFF",
                    },
                ),
                timeout_sec=120,
            )

        script = run.call_args.args[0]
        self.assertIn("set_property LOC $site_name $cell", script)
        self.assertIn("set_property BEL $bel_name $cell", script)
        self.assertIn("fpl26_exact_cell_matches", script)
        self.assertIn("get_cells -hier -quiet -filter $filter", script)
        self.assertNotIn("get_cells -hier -quiet *", script)
        self.assertIn("FPL26_REPLICA_PLACEMENT_BEGIN", script)
        self.assertIn("fpl26_put_record FPL26_REPLICA_PLACEMENT", script)
        self.assertNotIn('puts "FPL26_REPLICA_PLACEMENT', script)
        self.assertEqual(run.call_args.kwargs["timeout_sec"], 120)
        self.assertEqual(evidence["status"], "ok")
        self.assertEqual(evidence["replicas"][0]["after_loc"], "SLICE_X1Y2")

    def test_sync_replica_placements_raises_on_error_record(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_REPLICA_PLACEMENT_ERROR schema_version=1 status=error "
            "reason=placement_mismatch cell=top/u_clone"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)):
            with self.assertRaisesRegex(VivadoSessionError, "placement_mismatch"):
                session.sync_replica_placements(
                    (
                        {
                            "replica_cell": "top/u_clone",
                            "actual_site": "SLICE_X1Y2",
                            "actual_bel": "AFF",
                        },
                    ),
                    timeout_sec=120,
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

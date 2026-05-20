from __future__ import annotations

import unittest

from fpl26_agent.config import repo_root


class TclContractTests(unittest.TestCase):
    def _contest_helper(self) -> str:
        return (repo_root() / "tcl" / "contest_clock.tcl").read_text(encoding="utf-8")

    def _physopt_helper(self) -> str:
        return (repo_root() / "tcl" / "physopt_presets.tcl").read_text(encoding="utf-8")

    def _route_helper(self) -> str:
        return (repo_root() / "tcl" / "route_repair.tcl").read_text(encoding="utf-8")

    def test_contest_clock_helper_allows_multiple_matching_contest_clocks(self) -> None:
        helper = self._contest_helper()

        self.assertIn("if {$clock_count < 1}", helper)
        self.assertNotIn("clock_count != 1", helper)
        self.assertIn("get_timing_paths -setup -from $clocks -to $clocks", helper)
        self.assertIn("get_property REQUIREMENT $path", helper)
        self.assertIn("fpl26_query_contest_clock_and_critical_paths", helper)
        self.assertIn("fpl26_emit_contest_clock_from_path", helper)
        self.assertIn("fpl26_emit_contest_path", helper)

    def test_contest_path_nets_are_resolved_from_branch_pin_pairs(self) -> None:
        helper = self._contest_helper()

        self.assertIn("proc fpl26_branch_records_for_path {pins}", helper)
        self.assertIn("proc fpl26_branch_net_for_pair {source_pin sink_pin}", helper)
        self.assertIn("get_nets -segments -quiet -of_objects $pin", helper)
        self.assertIn("proc fpl26_reset_net_name_cache {}", helper)
        self.assertIn("set ::fpl26_net_name_cache($cache_key) $names", helper)
        self.assertIn("set common_immediate_names [fpl26_common_net_names $source_names $sink_names]", helper)
        self.assertIn("set net_name [fpl26_branch_net_for_pair $source_pin $sink_pin]", helper)
        self.assertIn("set nets [fpl26_join_branch_record_net_names $branch_records]", helper)
        self.assertIn("if {[lsearch -exact $common_names $source_name] >= 0}", helper)
        self.assertIn(
            "nets=%s net_source_pins=%s net_sink_pins=%s",
            helper,
        )
        self.assertNotIn("set nets [get_nets -quiet -of_objects $path]", helper)
        self.assertNotIn("fpl26_branch_pin_pairs_for_path", helper)
        self.assertLess(
            helper.index("set common_immediate_names [fpl26_common_net_names $source_names $sink_names]"),
            helper.index("set source_segments [fpl26_net_name_candidates_for_pin $source_pin 1]"),
        )

    def test_contest_critical_path_query_selects_diverse_paths(self) -> None:
        helper = self._contest_helper()

        self.assertIn("proc fpl26_query_diverse_contest_paths {clocks max_paths}", helper)
        self.assertIn("proc fpl26_select_diverse_timing_paths {raw_paths max_paths}", helper)
        self.assertIn("proc fpl26_diverse_path_key {path path_index}", helper)
        self.assertIn("proc fpl26_first_branch_key_for_path {path}", helper)
        self.assertIn("-unique_pins", helper)
        self.assertIn("set raw_limit $max_paths", helper)
        self.assertIn("set nworst_limit $max_paths", helper)
        self.assertIn("-nworst $nworst_limit -max_paths $raw_limit", helper)
        self.assertIn("policy=start_endpoint_first_branch_v1", helper)
        self.assertIn("FPL26_CONTEST_DIVERSE_PATHS", helper)
        self.assertNotIn("expr {$max_paths * 8}", helper)
        self.assertNotIn(
            "set paths [get_timing_paths -setup -from $clocks -to $clocks -nworst $max_paths -max_paths $max_paths]",
            helper,
        )

    def test_contest_path_branch_net_resolution_fails_on_ambiguous_nets(self) -> None:
        helper = self._contest_helper()

        self.assertIn("selected branch pins resolve to multiple common immediate nets", helper)
        self.assertIn(
            "selected branch pins resolve to multiple common net segments without an immediate endpoint match",
            helper,
        )
        self.assertIn("selected branch pins do not resolve to one aligned net segment", helper)
        self.assertIn("source_segments=%s sink_segments=%s", helper)

    def test_physopt_helper_exposes_only_named_bounded_presets(self) -> None:
        helper = self._physopt_helper()

        self.assertIn(
            "proc fpl26_physopt_preset {preset_name physopt_mode path_group}",
            helper,
        )
        self.assertIn("scoped_routing_opt", helper)
        self.assertIn("scoped_placement_routing_opt", helper)
        self.assertIn("proc fpl26_physopt_glob_escape", helper)
        self.assertIn("get_path_groups -quiet $lookup_name", helper)
        self.assertIn("fpl26_physopt_filter_exact_path_groups", helper)
        self.assertNotIn("proc fpl26_physopt_filter_exact_names", helper)
        self.assertNotIn("get_property NAME $object", helper)
        self.assertIn("-routing_opt -path_groups", helper)
        self.assertIn("-placement_opt -routing_opt -path_groups", helper)
        self.assertIn("fpl26_physopt_put_record FPL26_PHYSOPT_PRESET", helper)
        self.assertIn("fpl26_physopt_put_record FPL26_PHYSOPT_PRESET_ERROR", helper)
        self.assertIn("invalid_preset", helper)
        self.assertIn("phys_opt_design {*}$options", helper)
        self.assertNotIn("legacy_directive", helper)
        self.assertNotIn("invalid_directive", helper)
        self.assertNotIn("-directive", helper)
        self.assertNotIn("-retime", helper)
        self.assertNotIn("-force_replication_on_nets", helper)

    def test_route_helper_exposes_only_named_bounded_repair(self) -> None:
        helper = self._route_helper()

        self.assertIn(
            "proc fpl26_route_repair {repair_mode net_names pin_names}",
            helper,
        )
        self.assertIn("fpl26_route_repair_put_record FPL26_ROUTE_REPAIR", helper)
        self.assertIn("FPL26_ROUTE_REPAIR_ERROR", helper)
        self.assertIn("targeted_nets_auto_delay targeted_nets_delay", helper)
        self.assertNotIn("targeted_pins_auto_delay", helper)
        self.assertNotIn("preserve_runtime_repair", helper)
        self.assertIn("invalid_repair_mode", helper)
        self.assertIn("duplicate_scope", helper)
        self.assertIn("unresolved_net_exact", helper)
        self.assertIn("ambiguous_net_exact", helper)
        self.assertIn("route_design -nets $resolved_nets -auto_delay", helper)
        self.assertIn("route_design -nets $one_net -delay", helper)
        self.assertNotIn("route_design -pins", helper)
        self.assertNotIn("route_design -unroute", helper)
        self.assertNotIn("route_design -directive", helper)
        self.assertNotIn("route_design\n", helper)

    def test_route_helper_batches_auto_delay_but_not_timing_driven_delay_nets(self) -> None:
        helper = self._route_helper()

        self.assertIn("route_design -nets $resolved_nets -auto_delay", helper)
        self.assertIn("foreach net $resolved_nets", helper)
        self.assertIn("set one_net [list $net]", helper)
        self.assertIn("route_design -nets $one_net -delay", helper)
        self.assertNotIn("route_design -nets $resolved_nets -delay", helper)

    def test_route_helper_has_no_preserve_repair_fallback(self) -> None:
        helper = self._route_helper()

        self.assertNotIn("proc fpl26_route_require_partial_routing", helper)
        self.assertIn("report_route_status -boolean_check $check", helper)
        self.assertIn("PARTIALLY_ROUTED", helper)
        self.assertNotIn("preserve_repair_requires_partial_routing", helper)
        self.assertNotIn("route_design -preserve", helper)

    def test_route_helper_fails_when_repair_does_not_leave_clean_route(self) -> None:
        helper = self._route_helper()

        self.assertIn("proc fpl26_route_repair_route_status", helper)
        self.assertIn("ROUTED_FULLY", helper)
        self.assertIn("ERRORS_IN_ROUTES", helper)
        self.assertIn("route_not_clean", helper)
        self.assertIn("route_status [join $route_status_fields {|}]", helper)

    def test_route_helper_filters_vivado_pattern_lookup_to_exact_object_names(self) -> None:
        helper = self._route_helper()

        self.assertIn("proc fpl26_route_repair_glob_escape", helper)
        self.assertIn("proc fpl26_route_repair_filter_exact_names", helper)
        self.assertIn("set lookup_name [fpl26_route_repair_glob_escape $net_name]", helper)
        self.assertIn("set lookup_name [fpl26_route_repair_glob_escape $pin_name]", helper)
        self.assertIn("get_nets -quiet $lookup_name", helper)
        self.assertIn("get_pins -quiet $lookup_name", helper)
        self.assertIn("proc fpl26_route_repair_exact_name_filter", helper)
        self.assertIn("get_nets -quiet -hierarchical -filter $exact_filter", helper)
        self.assertIn("get_pins -quiet -hierarchical -filter $exact_filter", helper)
        self.assertIn("set object_name [get_property NAME $object]", helper)
        self.assertIn("if {$object_name eq $requested_name}", helper)
        self.assertIn("fpl26_route_repair_filter_exact_names $objects $net_name exact_objects", helper)
        self.assertIn("fpl26_route_repair_filter_exact_names $objects $pin_name exact_objects", helper)
        self.assertIn("unresolved_net_exact", helper)
        self.assertIn("ambiguous_net_exact", helper)
        self.assertIn("unresolved_pin_exact", helper)
        self.assertIn("ambiguous_pin_exact", helper)
        self.assertNotIn("lappend resolved_nets {*}$objects", helper)
        self.assertNotIn("lappend resolved_pins {*}$objects", helper)


if __name__ == "__main__":
    unittest.main()

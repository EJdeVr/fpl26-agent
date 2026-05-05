from __future__ import annotations

import unittest

from fpl26_agent.config import repo_root


class TclContractTests(unittest.TestCase):
    def _contest_helper(self) -> str:
        return (repo_root() / "tcl" / "contest_clock.tcl").read_text(encoding="utf-8")

    def _physopt_helper(self) -> str:
        return (repo_root() / "tcl" / "physopt_presets.tcl").read_text(encoding="utf-8")

    def _route_helper(self) -> str:
        return (repo_root() / "tcl" / "route_presets.tcl").read_text(encoding="utf-8")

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

        self.assertIn("proc fpl26_physopt_preset {preset_name directive}", helper)
        self.assertIn("physopt.runtime RuntimeOptimized", helper)
        self.assertIn("physopt.explore Explore", helper)
        self.assertIn("FPL26_PHYSOPT_PRESET schema_version=1 status=ok", helper)
        self.assertIn("FPL26_PHYSOPT_PRESET_ERROR schema_version=1 status=error", helper)
        self.assertIn("invalid_preset", helper)
        self.assertIn("invalid_directive", helper)
        self.assertIn("phys_opt_design {*}$options", helper)
        self.assertNotIn("-retime", helper)
        self.assertNotIn("-force_replication_on_nets", helper)

    def test_route_helper_exposes_only_named_bounded_presets(self) -> None:
        helper = self._route_helper()

        self.assertIn(
            "proc fpl26_route_preset {preset_name route_mode net_names pin_names route_directive}",
            helper,
        )
        self.assertIn("reroute.hot_branch reroute.shared_subpath", helper)
        self.assertIn("fpl26_route_put_record FPL26_ROUTE_PRESET", helper)
        self.assertIn("FPL26_ROUTE_PRESET_ERROR", helper)
        self.assertIn("invalid_preset", helper)
        self.assertIn("invalid_route_mode", helper)
        self.assertIn("empty_scope", helper)
        self.assertIn("duplicate_scope", helper)
        self.assertIn("unresolved_net_exact", helper)
        self.assertIn("ambiguous_net_exact", helper)
        self.assertIn("route_design -unroute -nets $resolved_nets", helper)
        self.assertIn("route_design -nets $resolved_nets", helper)
        self.assertIn("route_design -unroute -pins $resolved_pins", helper)
        self.assertIn("route_design -pins $resolved_pins", helper)
        self.assertNotIn("route_design -directive", helper)
        self.assertNotIn("route_design -preserve", helper)
        self.assertNotIn("route_design\n", helper)

    def test_route_helper_filters_vivado_pattern_lookup_to_exact_object_names(self) -> None:
        helper = self._route_helper()

        self.assertIn("proc fpl26_route_filter_exact_names", helper)
        self.assertIn("set object_name [get_property NAME $object]", helper)
        self.assertIn("if {$object_name eq $requested_name}", helper)
        self.assertIn("fpl26_route_filter_exact_names $objects $net_name exact_objects", helper)
        self.assertIn("fpl26_route_filter_exact_names $objects $pin_name exact_objects", helper)
        self.assertIn("unresolved_net_exact", helper)
        self.assertIn("ambiguous_net_exact", helper)
        self.assertIn("unresolved_pin_exact", helper)
        self.assertIn("ambiguous_pin_exact", helper)
        self.assertNotIn("lappend resolved_nets {*}$objects", helper)
        self.assertNotIn("lappend resolved_pins {*}$objects", helper)


if __name__ == "__main__":
    unittest.main()

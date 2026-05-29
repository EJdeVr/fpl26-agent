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

    def _feature_extraction_helper(self) -> str:
        return (repo_root() / "tcl" / "feature_extraction.tcl").read_text(encoding="utf-8")

    def test_contest_clock_helper_allows_multiple_matching_contest_clocks(self) -> None:
        helper = self._contest_helper()

        self.assertIn("if {$clock_count < 1}", helper)
        self.assertNotIn("clock_count != 1", helper)
        self.assertIn("get_timing_paths -setup -from $clocks -to $clocks", helper)
        self.assertIn("get_property REQUIREMENT $path", helper)
        self.assertIn("proc fpl26_query_worst_contest_clock_path {clocks}", helper)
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

        self.assertIn("proc fpl26_select_diverse_timing_paths {raw_paths max_paths}", helper)
        self.assertIn("proc fpl26_diverse_path_key {path path_index}", helper)
        self.assertIn("proc fpl26_first_branch_key_for_path {path}", helper)
        self.assertIn("proc fpl26_indexed_family_regex {pin_name}", helper)
        self.assertIn("proc fpl26_sample_indexed_family_pins", helper)
        self.assertIn("proc fpl26_collect_indexed_start_family_pins", helper)
        self.assertIn("proc fpl26_query_one_path_per_start_pin", helper)
        self.assertIn("proc fpl26_record_duplicate_dominance {candidate_paths}", helper)
        self.assertIn("set key [fpl26_diverse_path_key $path $path_index]", helper)
        self.assertIn("set duplicate_first_branches($key) [fpl26_first_branch_key_for_path $path]", helper)
        self.assertIn("proc fpl26_query_diverse_contest_paths {clocks max_paths {mandatory_paths {}}}", helper)
        self.assertIn("set raw_limit $max_paths", helper)
        self.assertIn("set nworst_limit [expr {max(1, min($max_paths, 8))}]", helper)
        self.assertIn("-sort_by group -nworst $nworst_limit -max_paths $raw_limit", helper)
        self.assertIn("set worst_path [fpl26_query_worst_contest_clock_path $clocks]", helper)
        self.assertIn("set seed_input_paths $mandatory_paths", helper)
        self.assertIn("set combined_paths $mandatory_paths", helper)
        self.assertIn("-from $pin -to $clocks -nworst 1 -max_paths 1", helper)
        self.assertIn("set large_family_sample_limit", helper)
        self.assertIn("set nearest_record_limit", helper)
        self.assertLess(
            helper.index("set nearest_record_limit"),
            helper.index("set spread_count"),
        )
        self.assertIn(
            "set family_path_query_limit [expr {min($max_paths, min(max(8, $max_paths / 2), 32))}]",
            helper,
        )
        self.assertIn(
            "fpl26_query_one_path_per_start_pin $family_pins $clocks $family_path_query_limit",
            helper,
        )
        self.assertIn("family_sampled_large=%d", helper)
        self.assertIn("large_family_sample_limit=%d", helper)
        self.assertIn("policy=start_endpoint_first_branch_plus_indexed_start_family_v4", helper)
        self.assertIn("FPL26_CONTEST_DIVERSE_PATHS", helper)
        self.assertIn("schema_version=3", helper)
        self.assertIn("raw_seed_count=%d", helper)
        self.assertIn("mandatory_count=%d", helper)
        self.assertIn("family_pin_count=%d", helper)
        self.assertIn("family_path_query_count=%d", helper)
        self.assertIn("combined_candidate_count=%d", helper)
        self.assertIn("emitted_count=%d", helper)
        self.assertIn("duplicate_skipped_count=%d", helper)
        self.assertIn("duplicate_group_count=%d", helper)
        self.assertIn("max_duplicate_group_size=%d", helper)
        self.assertIn("dominant_duplicate_startpoint=%s", helper)
        self.assertIn("dominant_duplicate_endpoint=%s", helper)
        self.assertIn("dominant_duplicate_first_branch=%s", helper)
        self.assertIn("dominant_duplicate_slack_min_ns=%.6f", helper)
        self.assertIn("dominant_duplicate_slack_max_ns=%.6f", helper)
        self.assertIn("family_skipped_unresolved=%d", helper)
        self.assertNotIn("unique_pins=%d", helper)
        self.assertNotIn("raw_count=%d", helper)
        self.assertNotIn("emitted=%d", helper)
        self.assertNotIn("skipped_duplicate=%d", helper)
        self.assertNotIn("family_skipped_large=%d", helper)
        self.assertIn(
            "fpl26_emit_contest_clock_from_path $clock_name $clock_count $worst_path",
            helper,
        )
        self.assertNotIn(
            "fpl26_emit_contest_clock_from_path $clock_name $clock_count [lindex $paths 0]",
            helper,
        )
        self.assertNotIn(
            "if {[llength $pins] > $max_family_pins} {\n            incr skipped_large\n            continue",
            helper,
        )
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

    def test_feature_extraction_caps_timing_path_object_evidence(self) -> None:
        helper = self._feature_extraction_helper()

        self.assertIn("proc fpl26_feature_limited_list", helper)
        self.assertIn("timing_path_max_ordered_pins $max_ordered_pins", helper)
        self.assertIn("ordered_pins [fpl26_feature_join_object_names $emitted_pins]", helper)
        self.assertIn("proc fpl26_feature_emit_minimal_timing_path", helper)
        self.assertNotIn("ordered_cells [fpl26_feature_join_object_names", helper)
        self.assertNotIn("ordered_nets [fpl26_feature_branch_net_names", helper)
        self.assertNotIn("evidence_limit_" + "branch_records", helper)

    def test_feature_extraction_bounds_branch_pair_work(self) -> None:
        helper = self._feature_extraction_helper()

        self.assertNotIn("proc fpl26_feature_" + "branch_extraction_for_path", helper)
        self.assertNotIn("proc fpl26_feature_" + "branch_records_for_path", helper)
        self.assertNotIn("proc fpl26_feature_" + "branch_net_for_pair", helper)
        self.assertNotIn("get_nets " + "-segments -quiet -of_objects $pin", helper)

    def test_emit_through_resolver_is_exact_and_read_only(self) -> None:
        helper = self._feature_extraction_helper()
        start = helper.index("proc fpl26_resolve_path_group_emit_through_objects")
        end = helper.index("\nproc ", start + 1)
        body = helper[start:end]

        self.assertIn("get_pins", body)
        self.assertIn("get_nets", body)
        self.assertIn("get_cells", body)
        self.assertIn("FPL26_FEATURE_EMIT_THROUGH_RESOLUTION_EXPORT", body)
        self.assertIn("FPL26_FEATURE_EMIT_THROUGH_RESOLUTION", body)
        self.assertNotIn("group_path", body)
        self.assertNotIn("report_timing -group", body)
        self.assertNotIn("get_timing_paths", body)
        self.assertNotIn("set_false_path", body)

    def test_generated_path_group_resolution_uses_read_only_object_resolution(self) -> None:
        helper = self._feature_extraction_helper()
        start = helper.index("proc fpl26_resolve_generated_path_group_tcl")
        end = helper.index("\nproc ", start + 1)
        body = helper[start:end]

        self.assertIn("array set generated_path_group_pin_cache {}", body)
        self.assertIn("array set generated_path_group_through_cache {}", body)
        self.assertIn(
            "fpl26_feature_resolve_generated_path_group_pin_list_cached "
            "generated_path_group_pin_cache generated_path_group_from",
            body,
        )
        self.assertIn(
            "fpl26_feature_resolve_generated_path_group_pin_list_cached "
            "generated_path_group_pin_cache generated_path_group_to",
            body,
        )
        self.assertIn(
            "fpl26_feature_resolve_generated_path_group_through_cached "
            "generated_path_group_through_cache",
            body,
        )
        self.assertIn("FPL26_FEATURE_GENERATED_PATH_GROUP_RESOLUTION", body)
        self.assertIn("FPL26_FEATURE_GENERATED_PATH_GROUP_RECORD", body)
        self.assertNotIn("group_path", body)
        self.assertNotIn("report_timing -group", body)
        self.assertNotIn("get_timing_paths", body)
        self.assertNotIn("set_false_path", body)
        self.assertNotIn("fpl26_validate_candidate_selector", helper)
        self.assertNotIn("fpl26_validate_generated_path_group", helper)

    def test_generated_path_group_resolution_cache_helpers_remain_strict(self) -> None:
        helper = self._feature_extraction_helper()

        pin_start = helper.index(
            "proc fpl26_feature_resolve_generated_path_group_pin_cached"
        )
        pin_end = helper.index("\nproc ", pin_start + 1)
        pin_body = helper[pin_start:pin_end]
        self.assertIn("upvar 1 $cache_var cache", pin_body)
        self.assertIn("fpl26_feature_resolve_pin $role $pin_name", pin_body)

        prewarm_start = helper.index(
            "proc fpl26_feature_prewarm_generated_path_group_pin_cache"
        )
        prewarm_end = helper.index("\nproc ", prewarm_start + 1)
        prewarm_body = helper[prewarm_start:prewarm_end]
        self.assertIn("get_pins -quiet $lookup_names", prewarm_body)
        self.assertIn("fpl26_feature_glob_escape $pin_name", prewarm_body)
        self.assertIn("fpl26_feature_resolve_pin $role $pin_name", prewarm_body)

        list_start = helper.index(
            "proc fpl26_feature_resolve_generated_path_group_pin_list_cached"
        )
        list_end = helper.index("\nproc ", list_start + 1)
        list_body = helper[list_start:list_end]
        self.assertIn("contains duplicate pin", list_body)
        self.assertIn(
            "fpl26_feature_prewarm_generated_path_group_pin_cache",
            list_body,
        )
        self.assertIn(
            "fpl26_feature_resolve_generated_path_group_pin_cached",
            list_body,
        )

        through_start = helper.index(
            "proc fpl26_feature_resolve_generated_path_group_through_cached"
        )
        through_end = helper.index("\nproc ", through_start + 1)
        through_body = helper[through_start:through_end]
        self.assertIn("upvar 1 $cache_var cache", through_body)
        self.assertIn(
            "fpl26_feature_resolve_exact_emit_through_object",
            through_body,
        )


if __name__ == "__main__":
    unittest.main()

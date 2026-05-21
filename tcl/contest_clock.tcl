proc fpl26_query_contest_clock {clock_name} {
    set clocks [get_clocks -quiet $clock_name]
    set clock_count [llength $clocks]
    if {$clock_count < 1} {
        puts "FPL26_CONTEST_CLOCK_ERROR reason=clock_resolution clock_name=$clock_name count=$clock_count"
        error "contest clock must resolve to at least one clock"
    }

    if {[catch {set worst_path [fpl26_query_worst_contest_clock_path $clocks]} err]} {
        puts "FPL26_CONTEST_CLOCK_ERROR reason=no_timing_path clock_name=$clock_name count=0"
        error $err
    }

    fpl26_emit_contest_clock_from_path $clock_name $clock_count $worst_path
}

proc fpl26_query_worst_contest_clock_path {clocks} {
    set paths [get_timing_paths -setup -from $clocks -to $clocks -nworst 1 -max_paths 1]
    if {[llength $paths] < 1} {
        error "no setup timing path found for contest clock"
    }
    return [lindex $paths 0]
}

proc fpl26_emit_contest_clock_from_path {clock_name clock_count path} {
    set period_ns [get_property REQUIREMENT $path]
    set slack_ns [get_property SLACK $path]
    set fmax_mhz [expr {1000.0 / ($period_ns - $slack_ns)}]
    set path_group [get_property GROUP $path]
    puts [format "FPL26_CONTEST_CLOCK schema_version=1 clock_name=%s clock_count=%d period_ns=%.6f wns_ns=%.6f fmax_mhz=%.6f path_group=%s" $clock_name $clock_count $period_ns $slack_ns $fmax_mhz $path_group]
}

proc fpl26_join_object_names {objects} {
    set names {}
    foreach object $objects {
        set name [get_property NAME $object]
        if {$name ne ""} {
            lappend names [fpl26_escape_name $name]
        }
    }
    if {[llength $names] == 0} {
        return "-"
    }
    return [join $names "|"]
}

proc fpl26_escape_name {name} {
    return [string map [list "\\" "\\\\" "|" "\\p" " " "\\s"] $name]
}

proc fpl26_pin_cell_name {pin} {
    set pin_name [get_property NAME $pin]
    set slash_index [string last "/" $pin_name]
    if {$slash_index < 0} {
        return $pin_name
    }
    return [string range $pin_name 0 [expr {$slash_index - 1}]]
}

proc fpl26_oriented_branch_pair {pin_a pin_b} {
    set direction_a [string toupper [get_property DIRECTION $pin_a]]
    set direction_b [string toupper [get_property DIRECTION $pin_b]]
    if {$direction_a eq "OUT" && $direction_b ne "OUT"} {
        return [list $pin_a $pin_b]
    }
    if {$direction_b eq "OUT" && $direction_a ne "OUT"} {
        return [list $pin_b $pin_a]
    }
    return [list $pin_a $pin_b]
}

proc fpl26_append_unique {values value} {
    if {$value eq ""} {
        return $values
    }
    if {[lsearch -exact $values $value] < 0} {
        lappend values $value
    }
    return $values
}

proc fpl26_reset_net_name_cache {} {
    catch {array unset ::fpl26_net_name_cache}
    array set ::fpl26_net_name_cache {}
}

proc fpl26_net_name_candidates_for_pin {pin use_segments} {
    set pin_name [get_property NAME $pin]
    set cache_key [format "%d|%s" $use_segments $pin_name]
    if {[info exists ::fpl26_net_name_cache($cache_key)]} {
        return $::fpl26_net_name_cache($cache_key)
    }
    set names {}
    if {$use_segments} {
        set nets [get_nets -segments -quiet -of_objects $pin]
    } else {
        set nets [get_nets -quiet -of_objects $pin]
    }
    foreach net $nets {
        set name [get_property NAME $net]
        set names [fpl26_append_unique $names $name]
    }
    set ::fpl26_net_name_cache($cache_key) $names
    return $names
}

proc fpl26_common_net_names {source_names sink_names} {
    set common {}
    foreach source_name $source_names {
        foreach sink_name $sink_names {
            if {$source_name eq $sink_name} {
                lappend common $source_name
                break
            }
        }
    }
    return [lsort -unique $common]
}

proc fpl26_branch_net_for_pair {source_pin sink_pin} {
    set source_names [fpl26_net_name_candidates_for_pin $source_pin 0]
    set sink_names [fpl26_net_name_candidates_for_pin $sink_pin 0]
    set common_immediate_names [fpl26_common_net_names $source_names $sink_names]
    if {[llength $common_immediate_names] == 1} {
        return [lindex $common_immediate_names 0]
    }
    if {[llength $common_immediate_names] > 1} {
        error [format "selected branch pins resolve to multiple common immediate nets: source_pin=%s sink_pin=%s common_nets=%s" \
            [get_property NAME $source_pin] [get_property NAME $sink_pin] [join $common_immediate_names ","]]
    }
    if {[llength $source_names] == 1 && [llength $sink_names] == 0} {
        return [lindex $source_names 0]
    }
    if {[llength $sink_names] == 1 && [llength $source_names] == 0} {
        return [lindex $sink_names 0]
    }

    set source_segments [fpl26_net_name_candidates_for_pin $source_pin 1]
    set sink_segments [fpl26_net_name_candidates_for_pin $sink_pin 1]
    set common_names [fpl26_common_net_names $source_segments $sink_segments]
    foreach source_name $source_names {
        if {[lsearch -exact $common_names $source_name] >= 0} {
            return $source_name
        }
    }
    foreach sink_name $sink_names {
        if {[lsearch -exact $common_names $sink_name] >= 0} {
            return $sink_name
        }
    }
    if {[llength $common_names] == 1} {
        return [lindex $common_names 0]
    }
    if {[llength $common_names] > 1} {
        error [format "selected branch pins resolve to multiple common net segments without an immediate endpoint match: source_pin=%s sink_pin=%s common_nets=%s" \
            [get_property NAME $source_pin] [get_property NAME $sink_pin] [join $common_names ","]]
    }
    error [format "selected branch pins do not resolve to one aligned net segment: source_pin=%s sink_pin=%s source_nets=%s sink_nets=%s source_segments=%s sink_segments=%s" \
        [get_property NAME $source_pin] [get_property NAME $sink_pin] [join $source_names ","] [join $sink_names ","] [join $source_segments ","] [join $sink_segments ","]]
}

proc fpl26_branch_records_for_path {pins} {
    set records {}
    set pin_count [llength $pins]
    for {set index 0} {$index < ($pin_count - 1)} {incr index} {
        set pin_a [lindex $pins $index]
        set pin_b [lindex $pins [expr {$index + 1}]]
        if {[fpl26_pin_cell_name $pin_a] ne [fpl26_pin_cell_name $pin_b]} {
            set pair [fpl26_oriented_branch_pair $pin_a $pin_b]
            set source_pin [lindex $pair 0]
            set sink_pin [lindex $pair 1]
            set net_name [fpl26_branch_net_for_pair $source_pin $sink_pin]
            lappend records [list $net_name $source_pin $sink_pin]
        }
    }
    return $records
}

proc fpl26_join_branch_record_net_names {branch_records} {
    set names {}
    foreach record $branch_records {
        set name [lindex $record 0]
        if {$name eq ""} {
            error "could not resolve selected branch net name"
        }
        lappend names [fpl26_escape_name $name]
    }
    if {[llength $names] == 0} {
        return "-"
    }
    return [join $names "|"]
}

proc fpl26_join_branch_pin_names {branch_records source_or_sink} {
    set names {}
    foreach record $branch_records {
        if {$source_or_sink eq "source"} {
            set pin [lindex $record 1]
        } else {
            set pin [lindex $record 2]
        }
        set name [get_property NAME $pin]
        if {$name eq ""} {
            error "could not resolve $source_or_sink branch pin name"
        }
        lappend names [fpl26_escape_name $name]
    }
    if {[llength $names] == 0} {
        return "-"
    }
    return [join $names "|"]
}

proc fpl26_emit_contest_path {index path} {
    set pins [get_pins -quiet -of_objects $path]
    set cells [get_cells -quiet -of_objects $path]
    set slack_ns [get_property SLACK $path]
    set requirement_ns [get_property REQUIREMENT $path]
    set datapath_delay_ns [get_property DATAPATH_DELAY $path]
    set net_delay_ns [get_property DATAPATH_NET_DELAY $path]
    set logic_delay_ns [get_property DATAPATH_LOGIC_DELAY $path]
    set logic_levels [get_property LOGIC_LEVELS $path]
    set group [get_property GROUP $path]
    set startpoint_pin [get_property STARTPOINT_PIN $path]
    set endpoint_pin [get_property ENDPOINT_PIN $path]
    # Critical-path pin ordering follows the official Apache-2.0 contest
    # extract_critical_path_pins convention: adjacent pins on the same cell
    # are cell arcs; adjacent pins on different cells are the routed net
    # branches used by analyze_net_detour. Net identity is resolved from the
    # same source/sink pair so multisink or site-local branches cannot drift
    # from the selected Vivado branch pins.
    set branch_records [fpl26_branch_records_for_path $pins]
    set nets [fpl26_join_branch_record_net_names $branch_records]
    set net_source_pins [fpl26_join_branch_pin_names $branch_records "source"]
    set net_sink_pins [fpl26_join_branch_pin_names $branch_records "sink"]
    puts [format "FPL26_CONTEST_PATH schema_version=1 index=%d slack_ns=%.6f requirement_ns=%.6f datapath_delay_ns=%.6f net_delay_ns=%.6f logic_delay_ns=%.6f logic_levels=%d group=%s startpoint_pin=%s endpoint_pin=%s pins=%s cells=%s nets=%s net_source_pins=%s net_sink_pins=%s" \
        $index $slack_ns $requirement_ns $datapath_delay_ns $net_delay_ns $logic_delay_ns $logic_levels $group [fpl26_escape_name $startpoint_pin] [fpl26_escape_name $endpoint_pin] \
        [fpl26_join_object_names $pins] [fpl26_join_object_names $cells] $nets $net_source_pins $net_sink_pins]
}

proc fpl26_first_branch_key_for_path {path} {
    set pins [get_pins -quiet -of_objects $path]
    set branch_records [fpl26_branch_records_for_path $pins]
    if {[llength $branch_records] < 1} {
        return [list "-" "-" "-"]
    }
    set first_branch [lindex $branch_records 0]
    set net_name [lindex $first_branch 0]
    set source_pin [get_property NAME [lindex $first_branch 1]]
    set sink_pin [get_property NAME [lindex $first_branch 2]]
    return [list $net_name $source_pin $sink_pin]
}

proc fpl26_diverse_path_key {path path_index} {
    set startpoint_pin [get_property STARTPOINT_PIN $path]
    set endpoint_pin [get_property ENDPOINT_PIN $path]
    if {[catch {set first_branch_key [fpl26_first_branch_key_for_path $path]}]} {
        set first_branch_key [list "unresolved_first_branch" "-" "-"]
    }
    return [list $startpoint_pin $endpoint_pin {*}$first_branch_key]
}

proc fpl26_regexp_escape {value} {
    set result ""
    foreach ch [split $value ""] {
        if {[string first $ch {.^$*+?()[]{}\|}] >= 0} {
            append result "\\$ch"
        } else {
            append result $ch
        }
    }
    return $result
}

proc fpl26_indexed_family_regex {pin_name} {
    set token_matches [regexp -indices -all -inline {\[[0-9]+\]} $pin_name]
    if {[llength $token_matches] < 1} {
        return ""
    }
    set last [lindex $token_matches end]
    set start [lindex $last 0]
    set stop [lindex $last 1]
    set prefix [string range $pin_name 0 [expr {$start - 1}]]
    set suffix [string range $pin_name [expr {$stop + 1}] end]
    return "^[fpl26_regexp_escape $prefix]\\\[[0-9]+\\\][fpl26_regexp_escape $suffix]$"
}

proc fpl26_last_index_value {pin_name} {
    set token_matches [regexp -indices -all -inline {\[[0-9]+\]} $pin_name]
    if {[llength $token_matches] < 1} {
        return -1
    }
    set last [lindex $token_matches end]
    set start [expr {[lindex $last 0] + 1}]
    set stop [expr {[lindex $last 1] - 1}]
    set digits [string trimleft [string range $pin_name $start $stop] "0"]
    if {$digits eq ""} {
        return 0
    }
    return $digits
}

proc fpl26_indexed_pin_records {pins} {
    set records {}
    foreach pin $pins {
        set pin_name [get_property NAME $pin]
        set index_value [fpl26_last_index_value $pin_name]
        if {$index_value < 0} {
            continue
        }
        set sort_key [format "%012d|%s" $index_value $pin_name]
        lappend records [list $sort_key $index_value $pin_name $pin]
    }
    return [lsort -index 0 $records]
}

proc fpl26_sample_indexed_family_pins {pins seed_pin_name sample_limit} {
    if {$sample_limit < 1} {
        return {}
    }
    set records [fpl26_indexed_pin_records $pins]
    set record_count [llength $records]
    if {$record_count < 1} {
        return {}
    }

    set seed_index [fpl26_last_index_value $seed_pin_name]
    set candidate_records {}
    set seed_record_added 0
    foreach record $records {
        if {[lindex $record 2] eq $seed_pin_name} {
            lappend candidate_records $record
            set seed_record_added 1
            break
        }
    }

    set nearest_record_limit [expr {max(1, min($sample_limit, max(4, ($sample_limit + 1) / 2)))}]
    set distance_records {}
    foreach record $records {
        if {$seed_record_added && [lindex $record 2] eq $seed_pin_name} {
            continue
        }
        set index_value [lindex $record 1]
        if {$seed_index >= 0} {
            set distance [expr {abs($index_value - $seed_index)}]
        } else {
            set distance 0
        }
        set distance_key [format "%012d|%012d|%s" $distance $index_value [lindex $record 2]]
        lappend distance_records [list $distance_key $record]
    }
    foreach distance_record [lsort -index 0 $distance_records] {
        if {[llength $candidate_records] >= $nearest_record_limit} {
            break
        }
        lappend candidate_records [lindex $distance_record 1]
    }

    set spread_count [expr {min($sample_limit, $record_count)}]
    if {$spread_count == 1} {
        lappend candidate_records [lindex $records 0]
    } else {
        for {set i 0} {$i < $spread_count} {incr i} {
            set position [expr {int((double($i) * double($record_count - 1) / double($spread_count - 1)) + 0.5)}]
            lappend candidate_records [lindex $records $position]
        }
    }

    set selected_pins {}
    catch {array unset seen_pin_names}
    array set seen_pin_names {}
    foreach record $candidate_records {
        if {[llength $selected_pins] >= $sample_limit} {
            break
        }
        set pin_name [lindex $record 2]
        if {[info exists seen_pin_names($pin_name)]} {
            continue
        }
        set seen_pin_names($pin_name) 1
        lappend selected_pins [lindex $record 3]
    }
    return $selected_pins
}

proc fpl26_collect_indexed_start_family_pins {seed_paths max_family_pins large_family_sample_limit} {
    set family_pins {}
    set family_count 0
    set sampled_large 0
    set skipped_large 0
    foreach path $seed_paths {
        set start_pin [get_property STARTPOINT_PIN $path]
        set pattern [fpl26_indexed_family_regex $start_pin]
        if {$pattern eq ""} {
            continue
        }
        set pins [get_pins -quiet -hierarchical -regexp $pattern]
        if {[llength $pins] < 2} {
            continue
        }
        incr family_count
        if {[llength $pins] > $max_family_pins} {
            set selected_pins [fpl26_sample_indexed_family_pins $pins $start_pin $large_family_sample_limit]
            if {[llength $selected_pins] < 1} {
                incr skipped_large
                continue
            }
            incr sampled_large
        } else {
            set selected_pins [fpl26_sample_indexed_family_pins $pins $start_pin [llength $pins]]
        }
        foreach pin $selected_pins {
            if {[lsearch -exact $family_pins $pin] < 0} {
                lappend family_pins $pin
            }
        }
    }
    return [list $family_pins $family_count $sampled_large $skipped_large]
}

proc fpl26_query_one_path_per_start_pin {pins clocks max_queries} {
    set paths {}
    set queried 0
    foreach pin $pins {
        if {$queried >= $max_queries} {
            break
        }
        incr queried
        set one_paths [get_timing_paths -setup -from $pin -to $clocks -nworst 1 -max_paths 1]
        foreach path $one_paths {
            lappend paths $path
        }
    }
    set ::fpl26_last_path_diversity_family_pin_queries $queried
    return $paths
}

proc fpl26_select_diverse_timing_paths {raw_paths max_paths} {
    set selected_paths {}
    set skipped_duplicate 0
    catch {array unset seen_diversity_keys}
    array set seen_diversity_keys {}
    set path_index 0
    foreach path $raw_paths {
        if {[llength $selected_paths] >= $max_paths} {
            break
        }
        incr path_index
        set diversity_key [fpl26_diverse_path_key $path $path_index]
        if {[info exists seen_diversity_keys($diversity_key)]} {
            incr skipped_duplicate
            continue
        }
        set seen_diversity_keys($diversity_key) 1
        lappend selected_paths $path
    }
    set ::fpl26_last_path_diversity_skipped_duplicate $skipped_duplicate
    return $selected_paths
}

proc fpl26_duplicate_first_branch_value {branch_key} {
    if {[llength $branch_key] < 1} {
        return "-"
    }
    set values {}
    foreach value $branch_key {
        lappend values [fpl26_escape_name $value]
    }
    return [join $values "|"]
}

proc fpl26_record_duplicate_dominance {candidate_paths} {
    catch {array unset duplicate_counts}
    catch {array unset duplicate_startpoints}
    catch {array unset duplicate_endpoints}
    catch {array unset duplicate_first_branches}
    catch {array unset duplicate_slack_min}
    catch {array unset duplicate_slack_max}
    array set duplicate_counts {}
    array set duplicate_startpoints {}
    array set duplicate_endpoints {}
    array set duplicate_first_branches {}
    array set duplicate_slack_min {}
    array set duplicate_slack_max {}

    set path_index 0
    foreach path $candidate_paths {
        incr path_index
        set key [fpl26_diverse_path_key $path $path_index]
        set slack_ns [get_property SLACK $path]
        if {![info exists duplicate_counts($key)]} {
            set duplicate_counts($key) 0
            set duplicate_startpoints($key) [get_property STARTPOINT_PIN $path]
            set duplicate_endpoints($key) [get_property ENDPOINT_PIN $path]
            set duplicate_first_branches($key) [fpl26_first_branch_key_for_path $path]
            set duplicate_slack_min($key) $slack_ns
            set duplicate_slack_max($key) $slack_ns
        }
        incr duplicate_counts($key)
        if {$slack_ns < $duplicate_slack_min($key)} {
            set duplicate_slack_min($key) $slack_ns
        }
        if {$slack_ns > $duplicate_slack_max($key)} {
            set duplicate_slack_max($key) $slack_ns
        }
    }

    set duplicate_group_count 0
    set dominant_group_size 0
    set dominant_key ""
    foreach key [lsort [array names duplicate_counts]] {
        set group_size $duplicate_counts($key)
        if {$group_size < 2} {
            continue
        }
        incr duplicate_group_count
        if {$dominant_key eq "" || $group_size > $dominant_group_size ||
            ($group_size == $dominant_group_size && $duplicate_slack_min($key) < $duplicate_slack_min($dominant_key))} {
            set dominant_group_size $group_size
            set dominant_key $key
        }
    }

    set ::fpl26_last_path_diversity_duplicate_group_count $duplicate_group_count
    set ::fpl26_last_path_diversity_max_duplicate_group_size $dominant_group_size
    if {$dominant_key eq ""} {
        set ::fpl26_last_path_diversity_dominant_duplicate_startpoint "-"
        set ::fpl26_last_path_diversity_dominant_duplicate_endpoint "-"
        set ::fpl26_last_path_diversity_dominant_duplicate_first_branch "-"
        set ::fpl26_last_path_diversity_dominant_duplicate_slack_min_ns 0.0
        set ::fpl26_last_path_diversity_dominant_duplicate_slack_max_ns 0.0
        return
    }

    set ::fpl26_last_path_diversity_dominant_duplicate_startpoint [fpl26_escape_name $duplicate_startpoints($dominant_key)]
    set ::fpl26_last_path_diversity_dominant_duplicate_endpoint [fpl26_escape_name $duplicate_endpoints($dominant_key)]
    set ::fpl26_last_path_diversity_dominant_duplicate_first_branch [fpl26_duplicate_first_branch_value $duplicate_first_branches($dominant_key)]
    set ::fpl26_last_path_diversity_dominant_duplicate_slack_min_ns $duplicate_slack_min($dominant_key)
    set ::fpl26_last_path_diversity_dominant_duplicate_slack_max_ns $duplicate_slack_max($dominant_key)
}

proc fpl26_query_diverse_contest_paths {clocks max_paths {mandatory_paths {}}} {
    set raw_limit $max_paths
    set nworst_limit [expr {max(1, min($max_paths, 8))}]
    set sort_by_group_used 1
    if {[catch {
        set raw_paths [get_timing_paths -setup -from $clocks -to $clocks -sort_by group -nworst $nworst_limit -max_paths $raw_limit]
    }]} {
        set sort_by_group_used 0
        set raw_paths [get_timing_paths -setup -from $clocks -to $clocks -nworst $nworst_limit -max_paths $raw_limit]
    }
    set seed_input_paths $mandatory_paths
    foreach path $raw_paths {
        lappend seed_input_paths $path
    }
    set seed_paths [fpl26_select_diverse_timing_paths $seed_input_paths $max_paths]
    set family_max_pins [expr {$max_paths * 2}]
    set large_family_sample_limit [expr {max(1, min($max_paths, max(8, ($max_paths + 1) / 2)))}]
    set family_result [fpl26_collect_indexed_start_family_pins $seed_paths $family_max_pins $large_family_sample_limit]
    set family_pins [lindex $family_result 0]
    set family_count [lindex $family_result 1]
    set family_sampled_large [lindex $family_result 2]
    set family_skipped_large [lindex $family_result 3]
    set family_path_query_limit [expr {min($max_paths, min(max(8, $max_paths / 2), 32))}]
    set family_paths [fpl26_query_one_path_per_start_pin $family_pins $clocks $family_path_query_limit]
    set combined_paths $mandatory_paths
    foreach path $raw_paths {
        lappend combined_paths $path
    }
    foreach path $family_paths {
        lappend combined_paths $path
    }
    fpl26_record_duplicate_dominance $combined_paths
    set paths [fpl26_select_diverse_timing_paths $combined_paths $max_paths]
    set ::fpl26_last_path_diversity_requested $max_paths
    set ::fpl26_last_path_diversity_raw_limit $raw_limit
    set ::fpl26_last_path_diversity_nworst_limit $nworst_limit
    set ::fpl26_last_path_diversity_raw_seed_count [llength $raw_paths]
    set ::fpl26_last_path_diversity_combined_candidate_count [llength $combined_paths]
    set ::fpl26_last_path_diversity_emitted_count [llength $paths]
    set ::fpl26_last_path_diversity_sort_by_group_used $sort_by_group_used
    set ::fpl26_last_path_diversity_mandatory_count [llength $mandatory_paths]
    set ::fpl26_last_path_diversity_seed_count [llength $seed_paths]
    set ::fpl26_last_path_diversity_family_count $family_count
    set ::fpl26_last_path_diversity_family_pin_count [llength $family_pins]
    set ::fpl26_last_path_diversity_family_path_query_limit $family_path_query_limit
    set ::fpl26_last_path_diversity_family_sampled_large $family_sampled_large
    set ::fpl26_last_path_diversity_family_skipped_unresolved $family_skipped_large
    set ::fpl26_last_path_diversity_family_max_pins $family_max_pins
    set ::fpl26_last_path_diversity_large_family_sample_limit $large_family_sample_limit
    return $paths
}

proc fpl26_emit_contest_path_diversity_evidence {} {
    puts [format "FPL26_CONTEST_DIVERSE_PATHS schema_version=3 requested=%d raw_limit=%d nworst_limit=%d raw_seed_count=%d mandatory_count=%d seed_count=%d family_count=%d family_pin_count=%d family_path_query_limit=%d family_path_query_count=%d combined_candidate_count=%d emitted_count=%d duplicate_skipped_count=%d duplicate_group_count=%d max_duplicate_group_size=%d dominant_duplicate_startpoint=%s dominant_duplicate_endpoint=%s dominant_duplicate_first_branch=%s dominant_duplicate_slack_min_ns=%.6f dominant_duplicate_slack_max_ns=%.6f sort_by_group=%d family_sampled_large=%d family_skipped_unresolved=%d family_max_pins=%d large_family_sample_limit=%d policy=start_endpoint_first_branch_plus_indexed_start_family_v4" \
        $::fpl26_last_path_diversity_requested \
        $::fpl26_last_path_diversity_raw_limit \
        $::fpl26_last_path_diversity_nworst_limit \
        $::fpl26_last_path_diversity_raw_seed_count \
        $::fpl26_last_path_diversity_mandatory_count \
        $::fpl26_last_path_diversity_seed_count \
        $::fpl26_last_path_diversity_family_count \
        $::fpl26_last_path_diversity_family_pin_count \
        $::fpl26_last_path_diversity_family_path_query_limit \
        $::fpl26_last_path_diversity_family_pin_queries \
        $::fpl26_last_path_diversity_combined_candidate_count \
        $::fpl26_last_path_diversity_emitted_count \
        $::fpl26_last_path_diversity_skipped_duplicate \
        $::fpl26_last_path_diversity_duplicate_group_count \
        $::fpl26_last_path_diversity_max_duplicate_group_size \
        $::fpl26_last_path_diversity_dominant_duplicate_startpoint \
        $::fpl26_last_path_diversity_dominant_duplicate_endpoint \
        $::fpl26_last_path_diversity_dominant_duplicate_first_branch \
        $::fpl26_last_path_diversity_dominant_duplicate_slack_min_ns \
        $::fpl26_last_path_diversity_dominant_duplicate_slack_max_ns \
        $::fpl26_last_path_diversity_sort_by_group_used \
        $::fpl26_last_path_diversity_family_sampled_large \
        $::fpl26_last_path_diversity_family_skipped_unresolved \
        $::fpl26_last_path_diversity_family_max_pins \
        $::fpl26_last_path_diversity_large_family_sample_limit]
}

proc fpl26_query_contest_critical_paths {clock_name max_paths} {
    fpl26_reset_net_name_cache
    set clocks [get_clocks -quiet $clock_name]
    set clock_count [llength $clocks]
    if {$clock_count < 1} {
        puts "FPL26_CONTEST_PATH_ERROR reason=clock_resolution clock_name=$clock_name count=$clock_count"
        error "contest clock must resolve to at least one clock"
    }
    if {$max_paths < 1} {
        error "max_paths must be positive"
    }

    set worst_path [fpl26_query_worst_contest_clock_path $clocks]
    set paths [fpl26_query_diverse_contest_paths $clocks $max_paths [list $worst_path]]
    if {[llength $paths] < 1} {
        puts "FPL26_CONTEST_PATH_ERROR reason=no_timing_path clock_name=$clock_name count=0"
        error "no setup timing path found for contest clock"
    }

    fpl26_emit_contest_path_diversity_evidence
    set index 0
    foreach path $paths {
        incr index
        fpl26_emit_contest_path $index $path
    }
}

proc fpl26_query_contest_clock_and_critical_paths {clock_name max_paths} {
    fpl26_reset_net_name_cache
    set clocks [get_clocks -quiet $clock_name]
    set clock_count [llength $clocks]
    if {$clock_count < 1} {
        puts "FPL26_CONTEST_PATH_ERROR reason=clock_resolution clock_name=$clock_name count=$clock_count"
        error "contest clock must resolve to at least one clock"
    }
    if {$max_paths < 1} {
        error "max_paths must be positive"
    }

    set worst_path [fpl26_query_worst_contest_clock_path $clocks]
    set paths [fpl26_query_diverse_contest_paths $clocks $max_paths [list $worst_path]]
    if {[llength $paths] < 1} {
        puts "FPL26_CONTEST_PATH_ERROR reason=no_timing_path clock_name=$clock_name count=0"
        error "no setup timing path found for contest clock"
    }

    fpl26_emit_contest_clock_from_path $clock_name $clock_count $worst_path
    fpl26_emit_contest_path_diversity_evidence
    set index 0
    foreach path $paths {
        incr index
        fpl26_emit_contest_path $index $path
    }
}

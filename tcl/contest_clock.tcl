proc fpl26_query_contest_clock {clock_name} {
    set clocks [get_clocks -quiet $clock_name]
    set clock_count [llength $clocks]
    if {$clock_count < 1} {
        puts "FPL26_CONTEST_CLOCK_ERROR reason=clock_resolution clock_name=$clock_name count=$clock_count"
        error "contest clock must resolve to at least one clock"
    }

    set paths [get_timing_paths -setup -from $clocks -to $clocks -nworst 1 -max_paths 1]
    if {[llength $paths] < 1} {
        puts "FPL26_CONTEST_CLOCK_ERROR reason=no_timing_path clock_name=$clock_name count=0"
        error "no setup timing path found for contest clock"
    }

    fpl26_emit_contest_clock_from_path $clock_name $clock_count [lindex $paths 0]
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

proc fpl26_query_diverse_contest_paths {clocks max_paths} {
    set raw_limit $max_paths
    set nworst_limit $max_paths
    set unique_pins_used 1
    if {[catch {
        set raw_paths [get_timing_paths -setup -from $clocks -to $clocks -nworst $nworst_limit -max_paths $raw_limit -unique_pins]
    }]} {
        set unique_pins_used 0
        set raw_paths [get_timing_paths -setup -from $clocks -to $clocks -nworst $nworst_limit -max_paths $raw_limit]
    }
    set paths [fpl26_select_diverse_timing_paths $raw_paths $max_paths]
    set ::fpl26_last_path_diversity_requested $max_paths
    set ::fpl26_last_path_diversity_raw_limit $raw_limit
    set ::fpl26_last_path_diversity_nworst_limit $nworst_limit
    set ::fpl26_last_path_diversity_raw_count [llength $raw_paths]
    set ::fpl26_last_path_diversity_emitted [llength $paths]
    set ::fpl26_last_path_diversity_unique_pins_used $unique_pins_used
    return $paths
}

proc fpl26_emit_contest_path_diversity_evidence {} {
    puts [format "FPL26_CONTEST_DIVERSE_PATHS schema_version=1 requested=%d raw_limit=%d nworst_limit=%d raw_count=%d emitted=%d skipped_duplicate=%d unique_pins=%d policy=start_endpoint_first_branch_v1" \
        $::fpl26_last_path_diversity_requested \
        $::fpl26_last_path_diversity_raw_limit \
        $::fpl26_last_path_diversity_nworst_limit \
        $::fpl26_last_path_diversity_raw_count \
        $::fpl26_last_path_diversity_emitted \
        $::fpl26_last_path_diversity_skipped_duplicate \
        $::fpl26_last_path_diversity_unique_pins_used]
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

    set paths [fpl26_query_diverse_contest_paths $clocks $max_paths]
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

    set paths [fpl26_query_diverse_contest_paths $clocks $max_paths]
    if {[llength $paths] < 1} {
        puts "FPL26_CONTEST_PATH_ERROR reason=no_timing_path clock_name=$clock_name count=0"
        error "no setup timing path found for contest clock"
    }

    fpl26_emit_contest_clock_from_path $clock_name $clock_count [lindex $paths 0]
    fpl26_emit_contest_path_diversity_evidence
    set index 0
    foreach path $paths {
        incr index
        fpl26_emit_contest_path $index $path
    }
}

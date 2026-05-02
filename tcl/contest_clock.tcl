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

proc fpl26_branch_pin_pairs_for_path {pins nets} {
    set pairs {}
    set pin_count [llength $pins]
    for {set index 0} {$index < ($pin_count - 1)} {incr index} {
        set pin_a [lindex $pins $index]
        set pin_b [lindex $pins [expr {$index + 1}]]
        if {[fpl26_pin_cell_name $pin_a] ne [fpl26_pin_cell_name $pin_b]} {
            lappend pairs [fpl26_oriented_branch_pair $pin_a $pin_b]
        }
    }
    if {[llength $pairs] != [llength $nets]} {
        error [format "could not resolve one source/sink branch pin pair per critical net: nets=%d branch_pairs=%d" [llength $nets] [llength $pairs]]
    }
    return $pairs
}

proc fpl26_join_branch_pin_names {branch_pairs source_or_sink} {
    set names {}
    foreach pair $branch_pairs {
        if {$source_or_sink eq "source"} {
            set pin [lindex $pair 0]
        } else {
            set pin [lindex $pair 1]
        }
        set name [get_property NAME $pin]
        if {$name eq ""} {
            error "could not resolve $source_or_sink branch pin name"
        }
        lappend names [fpl26_escape_name $name]
    }
    return [join $names "|"]
}

proc fpl26_emit_contest_path {index path} {
    set pins [get_pins -quiet -of_objects $path]
    set cells [get_cells -quiet -of_objects $path]
    set nets [get_nets -quiet -of_objects $path]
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
    # branches used by analyze_net_detour.
    set branch_pairs [fpl26_branch_pin_pairs_for_path $pins $nets]
    set net_source_pins [fpl26_join_branch_pin_names $branch_pairs "source"]
    set net_sink_pins [fpl26_join_branch_pin_names $branch_pairs "sink"]
    puts [format "FPL26_CONTEST_PATH schema_version=1 index=%d slack_ns=%.6f requirement_ns=%.6f datapath_delay_ns=%.6f net_delay_ns=%.6f logic_delay_ns=%.6f logic_levels=%d group=%s startpoint_pin=%s endpoint_pin=%s pins=%s cells=%s nets=%s net_source_pins=%s net_sink_pins=%s" \
        $index $slack_ns $requirement_ns $datapath_delay_ns $net_delay_ns $logic_delay_ns $logic_levels $group [fpl26_escape_name $startpoint_pin] [fpl26_escape_name $endpoint_pin] \
        [fpl26_join_object_names $pins] [fpl26_join_object_names $cells] [fpl26_join_object_names $nets] $net_source_pins $net_sink_pins]
}

proc fpl26_query_contest_critical_paths {clock_name max_paths} {
    set clocks [get_clocks -quiet $clock_name]
    set clock_count [llength $clocks]
    if {$clock_count < 1} {
        puts "FPL26_CONTEST_PATH_ERROR reason=clock_resolution clock_name=$clock_name count=$clock_count"
        error "contest clock must resolve to at least one clock"
    }
    if {$max_paths < 1} {
        error "max_paths must be positive"
    }

    set paths [get_timing_paths -setup -from $clocks -to $clocks -nworst $max_paths -max_paths $max_paths]
    if {[llength $paths] < 1} {
        puts "FPL26_CONTEST_PATH_ERROR reason=no_timing_path clock_name=$clock_name count=0"
        error "no setup timing path found for contest clock"
    }

    set index 0
    foreach path $paths {
        incr index
        fpl26_emit_contest_path $index $path
    }
}

proc fpl26_query_contest_clock_and_critical_paths {clock_name max_paths} {
    set clocks [get_clocks -quiet $clock_name]
    set clock_count [llength $clocks]
    if {$clock_count < 1} {
        puts "FPL26_CONTEST_PATH_ERROR reason=clock_resolution clock_name=$clock_name count=$clock_count"
        error "contest clock must resolve to at least one clock"
    }
    if {$max_paths < 1} {
        error "max_paths must be positive"
    }

    set paths [get_timing_paths -setup -from $clocks -to $clocks -nworst $max_paths -max_paths $max_paths]
    if {[llength $paths] < 1} {
        puts "FPL26_CONTEST_PATH_ERROR reason=no_timing_path clock_name=$clock_name count=0"
        error "no setup timing path found for contest clock"
    }

    fpl26_emit_contest_clock_from_path $clock_name $clock_count [lindex $paths 0]
    set index 0
    foreach path $paths {
        incr index
        fpl26_emit_contest_path $index $path
    }
}

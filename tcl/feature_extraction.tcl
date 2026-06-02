proc fpl26_feature_status_value {value} {
    set output {}
    foreach char [split $value {}] {
        scan $char %c code
        if {
            ($code >= 48 && $code <= 57)
            || ($code >= 65 && $code <= 90)
            || ($code >= 97 && $code <= 122)
            || $char in {. _ - / :}
        } {
            append output $char
        } else {
            append output %[format %02X $code]
        }
    }
    return $output
}

set ::fpl26_feature_default_timing_path_max_ordered_pins 1024

proc fpl26_feature_validate_positive_integer {field_name value} {
    if {![string is integer -strict $value] || $value < 1} {
        error "$field_name must be a positive integer"
    }
    return $value
}

proc fpl26_feature_validate_nonnegative_integer {field_name value} {
    if {![string is integer -strict $value] || $value < 0} {
        error "$field_name must be a non-negative integer"
    }
    return $value
}

proc fpl26_feature_put_record {record_name fields} {
    set parts [list $record_name]
    foreach {key value} $fields {
        lappend parts [format {%s=%s} $key [fpl26_feature_status_value $value]]
    }
    puts [join $parts { }]
}

proc fpl26_feature_error {step reason message} {
    fpl26_feature_put_record FPL26_FEATURE_TIMING_ERROR [list \
        schema_version 1 \
        status error \
        step $step \
        reason $reason \
        message $message]
}

proc fpl26_feature_global_error {step reason message} {
    fpl26_feature_put_record FPL26_FEATURE_GLOBAL_ERROR [list \
        schema_version 1 \
        status error \
        step $step \
        reason $reason \
        message $message]
}

proc fpl26_feature_table_cells {line} {
    set cells {}
    foreach cell [split $line "|"] {
        set trimmed [string trim $cell]
        if {$trimmed ne ""} {
            lappend cells $trimmed
        }
    }
    return $cells
}

proc fpl26_feature_summary_key {value} {
    set lowered [string tolower $value]
    regsub -all {[^a-z0-9]} $lowered "" normalized
    return $normalized
}

proc fpl26_feature_timing_summary_header_keys {line cells} {
    set normalized_cells {}
    foreach cell $cells {
        lappend normalized_cells [fpl26_feature_summary_key $cell]
    }
    if {
        [lsearch -exact $normalized_cells "wnsns"] >= 0
        && [lsearch -exact $normalized_cells "tnsns"] >= 0
    } {
        return $normalized_cells
    }

    set header_patterns [list \
        [list {WNS\s*\(ns\)} wnsns] \
        [list {TNS\s*\(ns\)} tnsns] \
        [list {TNS\s+Failing\s+Endpoints} tnsfailingendpoints] \
        [list {TNS\s+Total\s+Endpoints} tnstotalendpoints] \
        [list {WHS\s*\(ns\)} whsns] \
        [list {THS\s*\(ns\)} thsns] \
        [list {THS\s+Failing\s+Endpoints} thsfailingendpoints] \
        [list {THS\s+Total\s+Endpoints} thstotalendpoints] \
        [list {WPWS\s*\(ns\)} wpwsns] \
        [list {TPWS\s*\(ns\)} tpwsns] \
        [list {TPWS\s+Failing\s+Endpoints} tpwsfailingendpoints] \
        [list {TPWS\s+Total\s+Endpoints} tpwstotalendpoints]]
    set matches {}
    foreach pattern_and_key $header_patterns {
        set pattern [lindex $pattern_and_key 0]
        set key [lindex $pattern_and_key 1]
        if {[regexp -nocase -indices -- $pattern $line indices]} {
            lappend matches [list [lindex $indices 0] $key]
        }
    }
    if {[llength $matches] < 2} {
        return {}
    }
    set sorted [lsort -integer -index 0 $matches]
    set keys {}
    foreach match $sorted {
        lappend keys [lindex $match 1]
    }
    if {
        [lsearch -exact $keys "wnsns"] >= 0
        && [lsearch -exact $keys "tnsns"] >= 0
    } {
        return $keys
    }
    return {}
}

proc fpl26_feature_numeric_values_from_line {line} {
    set values {}
    foreach token [regexp -all -inline -- {[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?} $line] {
        lappend values [string map {"," ""} $token]
    }
    return $values
}

proc fpl26_feature_parse_timing_summary_values {report_text} {
    set header_keys {}
    foreach line [split $report_text "\n"] {
        set cells [fpl26_feature_table_cells $line]
        set maybe_header_keys [fpl26_feature_timing_summary_header_keys $line $cells]
        if {[llength $maybe_header_keys] > 0} {
            set header_keys $maybe_header_keys
            continue
        }
        if {[llength $header_keys] < 1} {
            continue
        }
        if {[llength $cells] >= [llength $header_keys]} {
            set candidate_values {}
            foreach cell $cells {
                lappend candidate_values [string map {"," ""} $cell]
            }
        } else {
            set candidate_values [fpl26_feature_numeric_values_from_line $line]
        }
        if {[llength $candidate_values] < [llength $header_keys]} {
            continue
        }
        set first_value [lindex $candidate_values 0]
        if {![string is double -strict $first_value]} {
            continue
        }
        set result [dict create]
        set count [expr {min([llength $header_keys], [llength $candidate_values])}]
        for {set index 0} {$index < $count} {incr index} {
            set key [lindex $header_keys $index]
            set value [lindex $candidate_values $index]
            dict set result $key $value
        }
        return $result
    }
    error "could not parse Design Timing Summary table from report_timing_summary output"
}

proc fpl26_feature_summary_value {summary_values keys field_name} {
    foreach key $keys {
        if {[dict exists $summary_values $key]} {
            set value [dict get $summary_values $key]
            if {[string is double -strict $value]} {
                return $value
            }
        }
    }
    error "could not parse $field_name from report_timing_summary output"
}

proc fpl26_feature_summary_int_value {summary_values keys field_name} {
    set value [fpl26_feature_summary_value $summary_values $keys $field_name]
    if {![string is integer -strict $value]} {
        error "could not parse integer $field_name from report_timing_summary output"
    }
    return $value
}

proc fpl26_feature_glob_escape {value} {
    return [string map {\\ \\\\ * \\* ? \\? [ \\[ ] \\]} [format "%s" $value]]
}

proc fpl26_feature_exact_name_filter {value} {
    set escaped_name [string map {\\ \\\\ \" \\\"} [format "%s" $value]]
    return [format {NAME == "%s"} $escaped_name]
}

proc fpl26_feature_escape_name {name} {
    return [string map [list "\\" "\\\\" "|" "\\p" " " "\\s"] $name]
}

proc fpl26_feature_join_names {names} {
    if {[llength $names] == 0} {
        return "-"
    }
    set escaped {}
    foreach name $names {
        if {$name ne ""} {
            lappend escaped [fpl26_feature_escape_name $name]
        }
    }
    if {[llength $escaped] == 0} {
        return "-"
    }
    return [join $escaped "|"]
}

proc fpl26_feature_join_object_names {objects} {
    set names {}
    foreach object $objects {
        set name [get_property NAME $object]
        if {$name ne ""} {
            lappend names $name
        }
    }
    return [fpl26_feature_join_names $names]
}

proc fpl26_feature_object_or_value_name {value} {
    if {$value eq ""} {
        return {}
    }
    if {![catch {get_property NAME $value} name] && $name ne ""} {
        return $name
    }
    return $value
}

proc fpl26_feature_limited_list {items limit} {
    set limit [fpl26_feature_validate_positive_integer limit $limit]
    set count [llength $items]
    if {$count <= $limit} {
        return $items
    }
    if {$limit == 1} {
        return [list [lindex $items 0]]
    }
    set head_count [expr {($limit + 1) / 2}]
    set tail_count [expr {$limit - $head_count}]
    set result {}
    for {set index 0} {$index < $head_count} {incr index} {
        lappend result [lindex $items $index]
    }
    set tail_start [expr {$count - $tail_count}]
    for {set index $tail_start} {$index < $count} {incr index} {
        if {$index >= $head_count} {
            lappend result [lindex $items $index]
        }
    }
    return $result
}

proc fpl26_feature_required_path_property {path prop_name} {
    if {[catch {get_property $prop_name $path} value]} {
        error "TIMING_PATH required property $prop_name could not be read: $value"
    }
    if {$value eq ""} {
        error "TIMING_PATH required property $prop_name is empty"
    }
    return $value
}

proc fpl26_feature_required_object_name_property {path prop_name} {
    return [fpl26_feature_object_or_value_name \
        [fpl26_feature_required_path_property $path $prop_name]]
}

proc fpl26_feature_required_numeric_path_property {path prop_name} {
    set value [fpl26_feature_required_path_property $path $prop_name]
    if {![string is double -strict $value]} {
        error "TIMING_PATH required property $prop_name is not numeric"
    }
    return $value
}

proc fpl26_feature_required_integer_path_property {path prop_name} {
    set value [fpl26_feature_required_path_property $path $prop_name]
    if {![string is integer -strict $value]} {
        error "TIMING_PATH required property $prop_name is not an integer"
    }
    return $value
}

proc fpl26_feature_timing_truth_path_fields {
    path_rank
    path
    {max_ordered_pins 1024}
} {
    set max_ordered_pins [fpl26_feature_validate_positive_integer max_ordered_pins $max_ordered_pins]
    set pins [get_pins -quiet -of_objects $path]
    if {[llength $pins] < 1} {
        error "get_pins -of_objects returned no ordered pins for timing path"
    }
    set slack_ns [fpl26_feature_required_numeric_path_property $path SLACK]
    set requirement_ns [fpl26_feature_required_numeric_path_property $path REQUIREMENT]
    set datapath_delay_ns [fpl26_feature_required_numeric_path_property $path DATAPATH_DELAY]
    set net_delay_ns [fpl26_feature_required_numeric_path_property $path DATAPATH_NET_DELAY]
    set logic_delay_ns [fpl26_feature_required_numeric_path_property $path DATAPATH_LOGIC_DELAY]
    set logic_levels [fpl26_feature_required_integer_path_property $path LOGIC_LEVELS]
    set startpoint_clock_delay_ns [fpl26_feature_required_numeric_path_property $path STARTPOINT_CLOCK_DELAY]
    set endpoint_clock_delay_ns [fpl26_feature_required_numeric_path_property $path ENDPOINT_CLOCK_DELAY]
    set clock_pessimism_ns [fpl26_feature_required_numeric_path_property $path CLOCK_PESSIMISM]
    set group [fpl26_feature_required_path_property $path GROUP]
    set startpoint_pin [fpl26_feature_required_object_name_property $path STARTPOINT_PIN]
    set endpoint_pin [fpl26_feature_required_object_name_property $path ENDPOINT_PIN]
    if {![string is double -strict $datapath_delay_ns] || double($datapath_delay_ns) <= 0.0} {
        error "DATAPATH_DELAY must be positive for timing path export"
    }
    if {double($net_delay_ns) < 0.0 || double($logic_delay_ns) < 0.0} {
        error "DATAPATH_NET_DELAY and DATAPATH_LOGIC_DELAY must be non-negative"
    }
    if {$logic_levels < 0} {
        error "LOGIC_LEVELS must be non-negative"
    }
    set net_delay_percent [expr {100.0 * double($net_delay_ns) / double($datapath_delay_ns)}]
    set logic_delay_percent [expr {100.0 * double($logic_delay_ns) / double($datapath_delay_ns)}]
    set setup_clock_skew_ns [expr {double($endpoint_clock_delay_ns) - double($startpoint_clock_delay_ns) + double($clock_pessimism_ns)}]
    set emitted_pins [fpl26_feature_limited_list $pins $max_ordered_pins]
    return [list \
        schema_version 1 \
        path_rank $path_rank \
        path_id [format "timing_path_%04d" $path_rank] \
        slack_ns [format %.6f $slack_ns] \
        requirement_ns [format %.6f $requirement_ns] \
        datapath_delay_ns [format %.6f $datapath_delay_ns] \
        net_delay_ns [format %.6f $net_delay_ns] \
        logic_delay_ns [format %.6f $logic_delay_ns] \
        net_delay_percent [format %.6f $net_delay_percent] \
        logic_delay_percent [format %.6f $logic_delay_percent] \
        logic_levels $logic_levels \
        setup_clock_skew_ns [format %.6f $setup_clock_skew_ns] \
        original_vivado_clock_group $group \
        timing_startpoint_pin [fpl26_feature_escape_name $startpoint_pin] \
        timing_endpoint_pin [fpl26_feature_escape_name $endpoint_pin] \
        ordered_pins [fpl26_feature_join_object_names $emitted_pins]]
}

proc fpl26_feature_emit_timing_truth_path {
    path_rank
    path
    {max_ordered_pins 1024}
} {
    fpl26_feature_put_record FPL26_FEATURE_TIMING_PATH \
        [fpl26_feature_timing_truth_path_fields \
            $path_rank $path $max_ordered_pins]
}

proc fpl26_feature_bool {value field_name} {
    set lowered [string tolower $value]
    if {$lowered in {1 true yes on}} {
        return true
    }
    if {$lowered in {0 false no off}} {
        return false
    }
    error "$field_name must be boolean"
}

proc fpl26_feature_clock_period {target_clock} {
    set clocks [get_clocks -quiet $target_clock]
    if {[llength $clocks] != 1} {
        error [format "target_clock '%s' resolves to %d clocks" $target_clock [llength $clocks]]
    }
    set period_ns [get_property PERIOD [lindex $clocks 0]]
    if {![string is double -strict $period_ns] || double($period_ns) <= 0.0} {
        error "target clock PERIOD property is missing or non-positive"
    }
    return $period_ns
}

proc fpl26_feature_emit_timing_summary {target_clock clock_period_ns} {
    set summary_text [report_timing_summary -return_string -no_detailed_paths]
    set summary_values [fpl26_feature_parse_timing_summary_values $summary_text]
    set setup_wns_ns [fpl26_feature_summary_value $summary_values {wnsns} setup_wns_ns]
    set setup_tns_ns [fpl26_feature_summary_value $summary_values {tnsns} setup_tns_ns]
    set setup_num_failing_endpoints [fpl26_feature_summary_int_value $summary_values {tnsfailingendpoints} setup_num_failing_endpoints]
    set hold_whs_ns [fpl26_feature_summary_value $summary_values {whsns} hold_whs_ns]
    set hold_ths_ns [fpl26_feature_summary_value $summary_values {thsns} hold_ths_ns]
    set hold_num_failing_endpoints [fpl26_feature_summary_int_value $summary_values {thsfailingendpoints} hold_num_failing_endpoints]
    fpl26_feature_put_record FPL26_TIMING_TRUTH_SUMMARY [list \
        schema_version 1 \
        status ok \
        source {Vivado report_timing_summary} \
        target_clock $target_clock \
        clock_period_ns [format %.6f $clock_period_ns] \
        setup_wns_ns [format %.6f $setup_wns_ns] \
        setup_tns_ns [format %.6f $setup_tns_ns] \
        setup_num_failing_endpoints $setup_num_failing_endpoints \
        hold_whs_ns [format %.6f $hold_whs_ns] \
        hold_ths_ns [format %.6f $hold_ths_ns] \
        hold_num_failing_endpoints $hold_num_failing_endpoints]
}

proc fpl26_export_timing_truth_snapshot {
    target_clock
    seed_pool_size
    seed_pool_nworst
    {max_ordered_pins 1024}
    {include_timing_summary true}
    {unique_pins true}
    {slack_lesser_than -}
    {query_strategy unique_pins_500_500}
} {
    set step validate_inputs
    if {[catch {
        if {$target_clock eq ""} {
            error "target_clock must be non-empty"
        }
        set seed_pool_size [fpl26_feature_validate_positive_integer seed_pool_size $seed_pool_size]
        set seed_pool_nworst [fpl26_feature_validate_positive_integer seed_pool_nworst $seed_pool_nworst]
        set max_ordered_pins [fpl26_feature_validate_positive_integer max_ordered_pins $max_ordered_pins]
        set include_timing_summary [fpl26_feature_bool $include_timing_summary include_timing_summary]
        set unique_pins [fpl26_feature_bool $unique_pins unique_pins]
        set slack_filter_applied_in none
        set slack_lesser_than_record -
        if {$slack_lesser_than ne "-"} {
            if {![string is double -strict $slack_lesser_than]} {
                error "slack_lesser_than must be '-' or a finite number"
            }
            set slack_lesser_than_record [format %.6f $slack_lesser_than]
            set slack_filter_applied_in vivado
        }

        set step resolve_clock
        set clock_period_ns [fpl26_feature_clock_period $target_clock]

        set step get_timing_paths
        set timing_query [list \
            -setup \
            -group $target_clock \
            -max_paths $seed_pool_size \
            -nworst $seed_pool_nworst]
        if {$unique_pins} {
            lappend timing_query -unique_pins
        }
        lappend timing_query -sort_by slack
        if {$slack_filter_applied_in eq "vivado"} {
            lappend timing_query -slack_lesser_than $slack_lesser_than
        }
        lappend timing_query -no_report_unconstrained
        set seed_pool [get_timing_paths {*}$timing_query]
        set queried_path_count [llength $seed_pool]
        set failing_path_count 0
        foreach path $seed_pool {
            set path_slack [get_property SLACK $path]
            if {[string is double -strict $path_slack] && double($path_slack) < 0.0} {
                incr failing_path_count
            }
        }

        fpl26_feature_put_record FPL26_TIMING_TRUTH_SNAPSHOT [list \
            schema_version 1 \
            status ok \
            target_clock $target_clock \
            source {Vivado get_timing_paths} \
            mode path_group_seed_pool \
            strategy $query_strategy \
            setup true \
            max_paths_requested $seed_pool_size \
            nworst_requested $seed_pool_nworst \
            unique_pins $unique_pins \
            sort_by slack \
            slack_lesser_than $slack_lesser_than_record \
            slack_filter_applied_in $slack_filter_applied_in \
            no_report_unconstrained true \
            timing_path_max_ordered_pins $max_ordered_pins \
            queried_path_count $queried_path_count \
            failing_path_count $failing_path_count \
            filtered_non_failing_path_count 0 \
            clock_period_ns [format %.6f $clock_period_ns] \
            include_timing_summary $include_timing_summary]

        set step emit_timing_paths
        set path_rank 0
        foreach path $seed_pool {
            incr path_rank
            fpl26_feature_emit_timing_truth_path \
                $path_rank $path $max_ordered_pins
        }

        if {$include_timing_summary} {
            set step report_timing_summary
            fpl26_feature_emit_timing_summary $target_clock $clock_period_ns
        }
    } message]} {
        fpl26_feature_error $step export_failed $message
        error $message
    }
}

proc fpl26_feature_emit_through_getter {object_kind} {
    if {$object_kind eq "pin"} {
        return get_pins
    }
    if {$object_kind eq "net"} {
        return get_nets
    }
    if {$object_kind eq "cell"} {
        return get_cells
    }
    error "unsupported emit-through object kind '$object_kind'"
}

proc fpl26_feature_resolve_exact_emit_through_object {object_kind object_name} {
    if {$object_name eq ""} {
        error "emit-through object name must be non-empty"
    }
    set exact_filter [fpl26_feature_exact_name_filter $object_name]
    set lookup_name [fpl26_feature_glob_escape $object_name]
    if {$object_kind eq "pin"} {
        set matches [get_pins -quiet $lookup_name]
        if {[llength $matches] == 0} {
            set matches [get_pins -quiet -hierarchical -filter $exact_filter]
        }
    } elseif {$object_kind eq "net"} {
        set matches [get_nets -quiet $lookup_name]
        if {[llength $matches] == 0} {
            set matches [get_nets -quiet -hierarchical -filter $exact_filter]
        }
    } elseif {$object_kind eq "cell"} {
        set matches [get_cells -quiet $lookup_name]
        if {[llength $matches] == 0} {
            set matches [get_cells -quiet -hierarchical -filter $exact_filter]
        }
    } else {
        error "unsupported emit-through object kind '$object_kind'"
    }
    set exact_matches {}
    foreach object $matches {
        set resolved_name [get_property NAME $object]
        if {$resolved_name eq $object_name} {
            lappend exact_matches $object
        }
    }
    return $exact_matches
}

proc fpl26_resolve_path_group_emit_through_candidate {group_name candidate_index object_kind object_name} {
    set status error
    set reason {}
    set message {}
    set through_count 0
    set resolved_object_name {}

    if {[catch {
        if {$group_name eq ""} {
            error "group_name must be non-empty"
        }
        if {![string is integer -strict $candidate_index] || $candidate_index < 0} {
            error "candidate_index must be a non-negative integer"
        }
        fpl26_feature_emit_through_getter $object_kind
        if {$object_name eq ""} {
            error "emit-through object name must be non-empty"
        }
        set through_objects [fpl26_feature_resolve_exact_emit_through_object $object_kind $object_name]
        set through_count [llength $through_objects]
        if {$through_count == 1} {
            set status ok
            set resolved_object_name [get_property NAME [lindex $through_objects 0]]
        } elseif {$through_count == 0} {
            set status unresolved
            set reason emit_through_unresolved
        } else {
            set status ambiguous
            set reason emit_through_ambiguous
        }
    } caught_message]} {
        set status error
        set reason emit_through_resolution_failed
        set message $caught_message
    }

    fpl26_feature_put_record FPL26_FEATURE_EMIT_THROUGH_RESOLUTION [list \
        schema_version 1 \
        status $status \
        source {Vivado single emit-through exact resolution} \
        group_name $group_name \
        candidate_index $candidate_index \
        object_kind $object_kind \
        object_name $object_name \
        through_count $through_count \
        resolved_object_name $resolved_object_name \
        reason $reason \
        message $message]
}

proc fpl26_feature_unique_list {values} {
    set result {}
    foreach value $values {
        if {$value eq ""} {
            continue
        }
        if {[lsearch -exact $result $value] < 0} {
            lappend result $value
        }
    }
    return $result
}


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

        set step resolve_clock
        set clock_period_ns [fpl26_feature_clock_period $target_clock]

        set step get_timing_paths
        set seed_pool [get_timing_paths \
            -setup \
            -group $target_clock \
            -max_paths $seed_pool_size \
            -nworst $seed_pool_nworst \
            -unique_pins \
            -sort_by slack \
            -slack_lesser_than 0.0 \
            -no_report_unconstrained]
        set queried_path_count [llength $seed_pool]

        fpl26_feature_put_record FPL26_TIMING_TRUTH_SNAPSHOT [list \
            schema_version 1 \
            status ok \
            target_clock $target_clock \
            source {Vivado get_timing_paths} \
            mode path_group_seed_pool \
            setup true \
            max_paths_requested $seed_pool_size \
            nworst_requested $seed_pool_nworst \
            unique_pins true \
            sort_by slack \
            slack_lesser_than 0.0 \
            slack_filter_applied_in vivado \
            no_report_unconstrained true \
            timing_path_max_ordered_pins $max_ordered_pins \
            queried_path_count $queried_path_count \
            failing_path_count $queried_path_count \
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

proc fpl26_feature_resolve_pin {role pin_name} {
    if {$pin_name eq ""} {
        error "$role must be non-empty"
    }
    set exact_filter [fpl26_feature_exact_name_filter $pin_name]
    set matches [get_pins -quiet -hierarchical -filter $exact_filter]
    set exact_matches [list]
    foreach pin $matches {
        set resolved_name [get_property NAME $pin]
        if {$resolved_name eq $pin_name} {
            lappend exact_matches $pin
        }
    }
    set count [llength $exact_matches]
    if {$count != 1} {
        error "$role exact pin resolution count was $count for pin '$pin_name'"
    }
    return [lindex $exact_matches 0]
}

proc fpl26_feature_resolve_pin_list {role pin_names require_non_empty} {
    if {$require_non_empty && [llength $pin_names] < 1} {
        error "$role must contain at least one pin"
    }
    set resolved {}
    set seen_names {}
    foreach pin_name $pin_names {
        if {[lsearch -exact $seen_names $pin_name] >= 0} {
            error "$role contains duplicate pin '$pin_name'"
        }
        lappend seen_names $pin_name
        lappend resolved [fpl26_feature_resolve_pin $role $pin_name]
    }
    return $resolved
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

proc fpl26_feature_resolve_generated_path_group_pin_cached {cache_var role pin_name} {
    upvar 1 $cache_var cache
    if {[info exists cache($pin_name)]} {
        return [lindex $cache($pin_name) 0]
    }
    set resolved [fpl26_feature_resolve_pin $role $pin_name]
    set cache($pin_name) [list $resolved]
    return $resolved
}

proc fpl26_feature_prewarm_generated_path_group_pin_cache {cache_var role pin_names} {
    upvar 1 $cache_var cache
    set missing_names {}
    set lookup_names {}
    foreach pin_name $pin_names {
        if {[info exists cache($pin_name)]} {
            continue
        }
        lappend missing_names $pin_name
        lappend lookup_names [fpl26_feature_glob_escape $pin_name]
    }
    if {[llength $missing_names] < 1} {
        return
    }
    array set batch_matches {}
    foreach pin_name $missing_names {
        set batch_matches($pin_name) {}
    }
    foreach pin [get_pins -quiet $lookup_names] {
        set resolved_name [get_property NAME $pin]
        if {[info exists batch_matches($resolved_name)]} {
            lappend batch_matches($resolved_name) $pin
        }
    }
    foreach pin_name $missing_names {
        set matches $batch_matches($pin_name)
        if {[llength $matches] == 1} {
            set cache($pin_name) [list [lindex $matches 0]]
        } else {
            set cache($pin_name) [list [fpl26_feature_resolve_pin $role $pin_name]]
        }
    }
}

proc fpl26_feature_resolve_generated_path_group_pin_list_cached {cache_var role pin_names require_non_empty} {
    upvar 1 $cache_var cache
    if {$require_non_empty && [llength $pin_names] < 1} {
        error "$role must contain at least one pin"
    }
    set resolved {}
    set seen_names {}
    foreach pin_name $pin_names {
        if {[lsearch -exact $seen_names $pin_name] >= 0} {
            error "$role contains duplicate pin '$pin_name'"
        }
        lappend seen_names $pin_name
    }
    fpl26_feature_prewarm_generated_path_group_pin_cache cache $role $seen_names
    foreach pin_name $pin_names {
        lappend resolved [fpl26_feature_resolve_generated_path_group_pin_cached cache $role $pin_name]
    }
    return $resolved
}

proc fpl26_feature_resolve_generated_path_group_through_cached {cache_var object_kind object_name} {
    upvar 1 $cache_var cache
    set cache_key [list $object_kind $object_name]
    if {[info exists cache($cache_key)]} {
        return [lindex $cache($cache_key) 0]
    }
    set exact_objects [fpl26_feature_resolve_exact_emit_through_object $object_kind $object_name]
    set cache($cache_key) [list $exact_objects]
    return $exact_objects
}

proc fpl26_resolve_path_group_emit_through_objects {requests} {
    set step validate_inputs
    if {[catch {
        set record_fields {}
        set seen_records {}
        array set lookup_cache {}
        set resolved_count 0
        set unresolved_count 0
        set ambiguous_count 0

        foreach request $requests {
            if {[llength $request] != 3} {
                error "emit-through resolution request must contain anchor_instance_id object_kind object_name"
            }
            lassign $request anchor_instance_id object_kind object_name
            if {$anchor_instance_id eq ""} {
                error "anchor_instance_id must be non-empty"
            }
            if {$object_name eq ""} {
                error "object_name must be non-empty"
            }
            set getter [fpl26_feature_emit_through_getter $object_kind]
            set record_key [list $anchor_instance_id $object_kind $object_name]
            if {[lsearch -exact $seen_records $record_key] >= 0} {
                continue
            }
            lappend seen_records $record_key
            set lookup_key [list $object_kind $object_name]
            if {[info exists lookup_cache($lookup_key)]} {
                lassign $lookup_cache($lookup_key) resolved_names
            } else {
                set exact_objects [fpl26_feature_resolve_exact_emit_through_object $object_kind $object_name]
                set resolved_names {}
                foreach object $exact_objects {
                    set resolved_name [get_property NAME $object]
                    if {$resolved_name ne ""} {
                        lappend resolved_names $resolved_name
                    }
                }
                set lookup_cache($lookup_key) [list $resolved_names]
            }
            set resolved_object_count [llength $resolved_names]
            set status unresolved
            set resolved_name {}
            if {$resolved_object_count == 1} {
                set status resolved
                set resolved_name [lindex $resolved_names 0]
                incr resolved_count
            } elseif {$resolved_object_count > 1} {
                set status ambiguous
                incr ambiguous_count
            } else {
                incr unresolved_count
            }
            lappend record_fields [list \
                schema_version 1 \
                anchor_instance_id $anchor_instance_id \
                object_kind $object_kind \
                object_name $object_name \
                getter $getter \
                status $status \
                resolved_name $resolved_name \
                resolved_names [fpl26_feature_join_names $resolved_names] \
                resolved_count $resolved_object_count]
        }

        fpl26_feature_put_record FPL26_FEATURE_EMIT_THROUGH_RESOLUTION_EXPORT [list \
            schema_version 1 \
            status ok \
            source {Vivado get_pins/get_nets/get_cells} \
            requested_object_count [llength $record_fields] \
            unique_lookup_count [array size lookup_cache] \
            resolved_object_count $resolved_count \
            unresolved_object_count $unresolved_count \
            ambiguous_object_count $ambiguous_count]
        foreach fields $record_fields {
            fpl26_feature_put_record FPL26_FEATURE_EMIT_THROUGH_RESOLUTION $fields
        }
    } message]} {
        fpl26_feature_error $step emit_through_resolution_failed $message
        error $message
    }
}

proc fpl26_resolve_generated_path_group_tcl {max_group_width groups} {
    set step validate_inputs
    if {[catch {
        if {![string is integer -strict $max_group_width] || $max_group_width < 1} {
            error "max_group_width must be a positive integer"
        }
        set record_fields {}
        set ok_count 0
        set failed_count 0
        set seen_predicates {}
        array set generated_path_group_pin_cache {}
        array set generated_path_group_through_cache {}

        foreach group $groups {
            set status ok
            set reason {}
            set message {}
            set group_name {}
            set group_kind {}
            set no_through_fallback false
            set from_names {}
            set to_names {}
            set through_kind {}
            set through_name {}
            set group_width 0
            set group_max_width $max_group_width
            set covered_seed_path_ids {}
            set from_count 0
            set to_count 0
            set through_count 0
            set duplicate_predicate false

            if {[catch {
                if {[llength $group] != 10} {
                    error "generated path-group record must contain 10 fields"
                }
                lassign $group \
                    group_name group_kind no_through_fallback from_names to_names \
                    through_kind through_name group_width group_max_width \
                    covered_seed_path_ids
                if {$group_name eq ""} {
                    error "group_name must be non-empty"
                }
                if {$group_kind ne "critical_path_branch_cluster" && $group_kind ne "exact_seed_boundary"} {
                    error "unsupported group_kind '$group_kind'"
                }
                if {$no_through_fallback ne "true" && $no_through_fallback ne "false"} {
                    error "no_through_fallback must be true or false"
                }
                if {[llength $from_names] < 1} {
                    error "from_set must contain at least one pin"
                }
                if {[llength $to_names] < 1} {
                    error "to_set must contain at least one pin"
                }
                if {[llength $covered_seed_path_ids] < 1} {
                    error "covered_seed_path_ids must not be empty"
                }
                if {![string is integer -strict $group_width] || $group_width < 0} {
                    error "group_width must be a non-negative integer"
                }
                if {![string is integer -strict $group_max_width] || $group_max_width < 1} {
                    error "group max width must be a positive integer"
                }
                if {$group_max_width > $max_group_width} {
                    error "group max width exceeds request max_group_width"
                }

                set unique_from [lsort -unique $from_names]
                set unique_to [lsort -unique $to_names]
                if {[llength $unique_from] != [llength $from_names]} {
                    error "from_set contains duplicate pins"
                }
                if {[llength $unique_to] != [llength $to_names]} {
                    error "to_set contains duplicate pins"
                }
                set computed_width [expr {[llength $unique_from] * [llength $unique_to]}]
                if {$computed_width != $group_width} {
                    error "group_width does not match from/to set sizes"
                }
                if {$group_width > $group_max_width} {
                    error "group_width exceeds max_group_width"
                }

                if {$group_kind eq "exact_seed_boundary"} {
                    if {$no_through_fallback ne "true"} {
                        error "exact_seed_boundary requires no_through_fallback"
                    }
                    if {$through_kind ne "" || $through_name ne ""} {
                        error "exact_seed_boundary must not include through object"
                    }
                    if {[llength $covered_seed_path_ids] != 1} {
                        error "exact_seed_boundary must cover exactly one seed path"
                    }
                } else {
                    if {$no_through_fallback ne "false"} {
                        error "clustered group cannot be no_through_fallback"
                    }
                    fpl26_feature_emit_through_getter $through_kind
                    if {$through_name eq ""} {
                        error "clustered group through_name must be non-empty"
                    }
                }

                set predicate_key [list \
                    $group_kind \
                    [lsort $covered_seed_path_ids] \
                    $unique_from \
                    $unique_to \
                    $through_kind \
                    $through_name \
                    $no_through_fallback]
                if {[lsearch -exact $seen_predicates $predicate_key] >= 0} {
                    set duplicate_predicate true
                    error "duplicate generated path-group predicate"
                }
                lappend seen_predicates $predicate_key

                set from_objects [fpl26_feature_resolve_generated_path_group_pin_list_cached generated_path_group_pin_cache generated_path_group_from $from_names 1]
                set to_objects [fpl26_feature_resolve_generated_path_group_pin_list_cached generated_path_group_pin_cache generated_path_group_to $to_names 1]
                set from_count [llength $from_objects]
                set to_count [llength $to_objects]

                if {$group_kind ne "exact_seed_boundary"} {
                    set through_objects [fpl26_feature_resolve_generated_path_group_through_cached generated_path_group_through_cache $through_kind $through_name]
                    set through_count [llength $through_objects]
                    if {$through_count != 1} {
                        error [format "through object exact resolution count was %d for '%s'" $through_count $through_name]
                    }
                }
            } group_message]} {
                set status error
                set reason generated_path_group_resolution_failed
                set message $group_message
            }

            if {$status eq "ok"} {
                incr ok_count
            } else {
                incr failed_count
            }
            lappend record_fields [list \
                schema_version 1 \
                status $status \
                group_name $group_name \
                group_kind $group_kind \
                no_through_fallback $no_through_fallback \
                from_count $from_count \
                to_count $to_count \
                through_count $through_count \
                through_kind $through_kind \
                through_name $through_name \
                group_width $group_width \
                max_group_width $group_max_width \
                duplicate_predicate $duplicate_predicate \
                reason $reason \
                message $message]
        }

        fpl26_feature_put_record FPL26_FEATURE_GENERATED_PATH_GROUP_RESOLUTION [list \
            schema_version 1 \
            status ok \
            source {Vivado generated path-group Tcl cheap resolution} \
            group_count [llength $groups] \
            ok_group_count $ok_count \
            failed_group_count $failed_count \
            max_group_width $max_group_width]
        foreach fields $record_fields {
            fpl26_feature_put_record FPL26_FEATURE_GENERATED_PATH_GROUP_RECORD $fields
        }
    } message]} {
        fpl26_feature_error $step generated_path_group_resolution_failed $message
        error $message
    }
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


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
set ::fpl26_feature_default_timing_path_max_ordered_cells 1024
set ::fpl26_feature_default_timing_path_max_branch_records 1024
set ::fpl26_feature_default_timing_path_branch_pair_scan_limit 128
set ::fpl26_feature_default_timing_path_segment_fallback_limit 16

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

proc fpl26_feature_selector_error {candidate_group_id step reason message} {
    fpl26_feature_put_record FPL26_FEATURE_SELECTOR_ERROR [list \
        schema_version 1 \
        status error \
        candidate_group_id $candidate_group_id \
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

proc fpl26_collect_global_context_timing {target_clock} {
    set step validate_inputs
    if {[catch {
        if {$target_clock eq ""} {
            error "target_clock must be non-empty"
        }
        set step resolve_clock
        set clocks [get_clocks -quiet $target_clock]
        if {[llength $clocks] != 1} {
            error [format "target_clock '%s' resolves to %d clocks" $target_clock [llength $clocks]]
        }
        set clock [lindex $clocks 0]
        set period_ns [get_property PERIOD $clock]
        if {![string is double -strict $period_ns] || double($period_ns) <= 0.0} {
            error "target clock PERIOD property is missing or non-positive"
        }

        set step report_timing_summary
        set summary_text [report_timing_summary -return_string -no_detailed_paths]
        set summary_values [fpl26_feature_parse_timing_summary_values $summary_text]
        set setup_wns_ns [fpl26_feature_summary_value $summary_values {wnsns} setup_wns_ns]
        set setup_tns_ns [fpl26_feature_summary_value $summary_values {tnsns} setup_tns_ns]
        set setup_num_failing_endpoints [fpl26_feature_summary_int_value $summary_values {tnsfailingendpoints} setup_num_failing_endpoints]
        set hold_whs_ns [fpl26_feature_summary_value $summary_values {whsns} hold_whs_ns]
        set hold_ths_ns [fpl26_feature_summary_value $summary_values {thsns} hold_ths_ns]
        set hold_num_failing_endpoints [fpl26_feature_summary_int_value $summary_values {thsfailingendpoints} hold_num_failing_endpoints]

        fpl26_feature_put_record FPL26_FEATURE_GLOBAL_TIMING [list \
            schema_version 1 \
            status ok \
            source {Vivado report_timing_summary} \
            target_clock $target_clock \
            clock_period_ns [format %.6f $period_ns] \
            setup_wns_ns [format %.6f $setup_wns_ns] \
            setup_tns_ns [format %.6f $setup_tns_ns] \
            setup_num_failing_endpoints $setup_num_failing_endpoints \
            hold_whs_ns [format %.6f $hold_whs_ns] \
            hold_ths_ns [format %.6f $hold_ths_ns] \
            hold_num_failing_endpoints $hold_num_failing_endpoints]
    } message]} {
        fpl26_feature_global_error $step global_timing_collection_failed $message
        error $message
    }
}

proc fpl26_feature_utilization_percent {report_text aliases} {
    foreach line [split $report_text "\n"] {
        set cells [fpl26_feature_table_cells $line]
        if {[llength $cells] < 2} {
            continue
        }
        set row_name [string tolower [lindex $cells 0]]
        set matched false
        foreach alias $aliases {
            set alias_lower [string tolower $alias]
            if {$row_name eq $alias_lower || [string first $alias_lower $row_name] >= 0} {
                set matched true
                break
            }
        }
        if {$matched ne "true"} {
            continue
        }
        for {set index [expr {[llength $cells] - 1}]} {$index >= 1} {incr index -1} {
            set value [string map {"," "" "%" ""} [lindex $cells $index]]
            if {[string is double -strict $value]} {
                return $value
            }
        }
    }
    return {}
}

proc fpl26_collect_global_context_utilization {} {
    set step report_utilization
    if {[catch {
        set utilization_text [report_utilization -return_string]
        set lut_percent [fpl26_feature_utilization_percent $utilization_text {{CLB LUTs} {Slice LUTs}}]
        set ff_percent [fpl26_feature_utilization_percent $utilization_text {{CLB Registers} {Slice Registers}}]
        set bram_percent [fpl26_feature_utilization_percent $utilization_text {{Block RAM Tile} {Block RAM}}]
        set dsp_percent [fpl26_feature_utilization_percent $utilization_text {{DSPs} {DSP}}]
        set uram_percent [fpl26_feature_utilization_percent $utilization_text {{URAM}}]
        fpl26_feature_put_record FPL26_FEATURE_GLOBAL_UTILIZATION [list \
            schema_version 1 \
            status ok \
            source {Vivado report_utilization} \
            lut_percent $lut_percent \
            ff_percent $ff_percent \
            bram_percent $bram_percent \
            dsp_percent $dsp_percent \
            uram_percent $uram_percent]
    } message]} {
        fpl26_feature_global_error $step global_utilization_collection_failed $message
        error $message
    }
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

proc fpl26_feature_safe_path_property {path prop_name} {
    if {[lsearch -exact [list_property $path] $prop_name] < 0} {
        return {}
    }
    if {[catch {get_property $prop_name $path} value]} {
        return {}
    }
    return $value
}

proc fpl26_feature_safe_path_name_property {path prop_name} {
    return [fpl26_feature_object_or_value_name [fpl26_feature_safe_path_property $path $prop_name]]
}

proc fpl26_feature_safe_numeric_property {path prop_name} {
    set value [fpl26_feature_safe_path_property $path $prop_name]
    if {$value eq "" || ![string is double -strict $value]} {
        return {}
    }
    return $value
}

proc fpl26_feature_format_optional_number {value} {
    if {$value eq ""} {
        return {}
    }
    return [format %.6f $value]
}

proc fpl26_feature_required_path_properties {} {
    return [list \
        SLACK \
        REQUIREMENT \
        DATAPATH_DELAY \
        DATAPATH_NET_DELAY \
        DATAPATH_LOGIC_DELAY \
        LOGIC_LEVELS \
        GROUP \
        STARTPOINT_PIN \
        ENDPOINT_PIN]
}

proc fpl26_feature_validate_path_properties {path} {
    set available [list_property $path]
    set missing {}
    foreach prop_name [fpl26_feature_required_path_properties] {
        if {[lsearch -exact $available $prop_name] < 0} {
            lappend missing $prop_name
        }
    }
    if {[llength $missing] > 0} {
        error "TIMING_PATH missing required properties: [join $missing ,]"
    }
}

proc fpl26_feature_pin_cell_name {pin} {
    set pin_name [get_property NAME $pin]
    set slash_index [string last "/" $pin_name]
    if {$slash_index < 0} {
        return $pin_name
    }
    return [string range $pin_name 0 [expr {$slash_index - 1}]]
}

proc fpl26_feature_oriented_branch_pair {pin_a pin_b} {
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

proc fpl26_feature_append_unique {values value} {
    if {$value eq ""} {
        return $values
    }
    if {[lsearch -exact $values $value] < 0} {
        lappend values $value
    }
    return $values
}

proc fpl26_feature_reset_net_name_cache {} {
    catch {array unset ::fpl26_feature_net_name_cache}
    array set ::fpl26_feature_net_name_cache {}
}

proc fpl26_feature_net_name_candidates_for_pin {pin use_segments} {
    set pin_name [get_property NAME $pin]
    set cache_key [format "%d|%s" $use_segments $pin_name]
    if {[info exists ::fpl26_feature_net_name_cache($cache_key)]} {
        return $::fpl26_feature_net_name_cache($cache_key)
    }
    set names {}
    if {$use_segments} {
        set nets [get_nets -segments -quiet -of_objects $pin]
    } else {
        set nets [get_nets -quiet -of_objects $pin]
    }
    foreach net $nets {
        set name [get_property NAME $net]
        set names [fpl26_feature_append_unique $names $name]
    }
    set ::fpl26_feature_net_name_cache($cache_key) $names
    return $names
}

proc fpl26_feature_common_net_names {source_names sink_names} {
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

proc fpl26_feature_inter_cell_branch_pair {pin_a pin_b} {
    if {[fpl26_feature_pin_cell_name $pin_a] eq [fpl26_feature_pin_cell_name $pin_b]} {
        return {}
    }
    return [fpl26_feature_oriented_branch_pair $pin_a $pin_b]
}

proc fpl26_feature_branch_net_for_pair {
    source_pin
    sink_pin
    segment_fallback_limit
    segment_fallback_attempted_count_var
    segment_fallback_skipped_by_budget_var
} {
    upvar 1 $segment_fallback_attempted_count_var segment_fallback_attempted_count
    upvar 1 $segment_fallback_skipped_by_budget_var segment_fallback_skipped_by_budget
    set source_names [fpl26_feature_net_name_candidates_for_pin $source_pin 0]
    set sink_names [fpl26_feature_net_name_candidates_for_pin $sink_pin 0]
    set common_immediate_names [fpl26_feature_common_net_names $source_names $sink_names]
    if {[llength $common_immediate_names] == 1} {
        return [dict create status resolved_immediate net_name [lindex $common_immediate_names 0]]
    }
    if {[llength $common_immediate_names] > 1} {
        error [format "selected branch pins resolve to multiple common immediate nets: source_pin=%s sink_pin=%s common_nets=%s" \
            [get_property NAME $source_pin] [get_property NAME $sink_pin] [join $common_immediate_names ","]]
    }
    if {[llength $source_names] == 1 && [llength $sink_names] == 0} {
        return [dict create status resolved_immediate net_name [lindex $source_names 0]]
    }
    if {[llength $sink_names] == 1 && [llength $source_names] == 0} {
        return [dict create status resolved_immediate net_name [lindex $sink_names 0]]
    }

    if {$segment_fallback_attempted_count >= $segment_fallback_limit} {
        incr segment_fallback_skipped_by_budget
        return [dict create status segment_fallback_skipped_budget net_name {}]
    }

    incr segment_fallback_attempted_count
    set source_segments [fpl26_feature_net_name_candidates_for_pin $source_pin 1]
    set sink_segments [fpl26_feature_net_name_candidates_for_pin $sink_pin 1]
    set common_names [fpl26_feature_common_net_names $source_segments $sink_segments]
    foreach source_name $source_names {
        if {[lsearch -exact $common_names $source_name] >= 0} {
            return [dict create status resolved_with_segments net_name $source_name]
        }
    }
    foreach sink_name $sink_names {
        if {[lsearch -exact $common_names $sink_name] >= 0} {
            return [dict create status resolved_with_segments net_name $sink_name]
        }
    }
    if {[llength $common_names] == 1} {
        return [dict create status resolved_with_segments net_name [lindex $common_names 0]]
    }
    if {[llength $common_names] > 1} {
        error [format "selected branch pins resolve to multiple common net segments without an immediate endpoint match: source_pin=%s sink_pin=%s common_nets=%s" \
            [get_property NAME $source_pin] [get_property NAME $sink_pin] [join $common_names ","]]
    }
    return [dict create status unresolved_no_common_net net_name {}]
}

proc fpl26_feature_branch_extraction_for_path {
    pins
    branch_pair_scan_limit
    segment_fallback_limit
} {
    set branch_pair_scan_limit [fpl26_feature_validate_positive_integer branch_pair_scan_limit $branch_pair_scan_limit]
    set segment_fallback_limit [fpl26_feature_validate_nonnegative_integer segment_fallback_limit $segment_fallback_limit]
    set records {}
    set pin_count [llength $pins]
    set adjacent_pair_count [expr {max(0, $pin_count - 1)}]
    set candidate_inter_cell_pair_count_seen 0
    set candidate_inter_cell_pair_count_known true
    set candidate_inter_cell_pair_count 0
    set branch_pairs_scanned 0
    set branch_pairs_skipped_by_budget_known true
    set branch_pairs_skipped_by_budget 0
    set unscanned_adjacent_pair_count_upper_bound 0
    set segment_fallback_attempted_count 0
    set segment_fallback_skipped_by_budget 0
    set resolved_immediate_count 0
    set resolved_with_segments_count 0
    set unresolved_no_common_net_count 0
    set unresolved_branch_pair_count 0

    for {set index 0} {$index < $adjacent_pair_count} {incr index} {
        set pin_a [lindex $pins $index]
        set pin_b [lindex $pins [expr {$index + 1}]]
        set pair [fpl26_feature_inter_cell_branch_pair $pin_a $pin_b]
        if {[llength $pair] != 2} {
            continue
        }
        incr candidate_inter_cell_pair_count_seen
        if {$branch_pairs_scanned >= $branch_pair_scan_limit} {
            set candidate_inter_cell_pair_count_known false
            set branch_pairs_skipped_by_budget_known false
            set unscanned_adjacent_pair_count_upper_bound [expr {$adjacent_pair_count - $index}]
            break
        }
        incr branch_pairs_scanned
        set source_pin [lindex $pair 0]
        set sink_pin [lindex $pair 1]
        set resolution [fpl26_feature_branch_net_for_pair \
            $source_pin $sink_pin $segment_fallback_limit \
            segment_fallback_attempted_count segment_fallback_skipped_by_budget]
        set resolution_status [dict get $resolution status]
        set net_name [dict get $resolution net_name]
        if {$resolution_status eq "resolved_immediate"} {
            incr resolved_immediate_count
            lappend records [list $net_name $source_pin $sink_pin]
        } elseif {$resolution_status eq "resolved_with_segments"} {
            incr resolved_with_segments_count
            lappend records [list $net_name $source_pin $sink_pin]
        } elseif {$resolution_status eq "segment_fallback_skipped_budget"} {
            incr unresolved_branch_pair_count
        } elseif {$resolution_status eq "unresolved_no_common_net"} {
            incr unresolved_no_common_net_count
            incr unresolved_branch_pair_count
        } else {
            error "unsupported branch net resolution status '$resolution_status'"
        }
    }

    if {$candidate_inter_cell_pair_count_known} {
        set candidate_inter_cell_pair_count $candidate_inter_cell_pair_count_seen
        set branch_pairs_skipped_by_budget [expr {$candidate_inter_cell_pair_count - $branch_pairs_scanned}]
    } else {
        set candidate_inter_cell_pair_count $candidate_inter_cell_pair_count_seen
        set branch_pairs_skipped_by_budget 0
    }

    set first_data_source_pin {}
    set capture_data_pin {}
    if {[llength $records] > 0} {
        set first_record [lindex $records 0]
        set last_record [lindex $records end]
        set first_data_source_pin [get_property NAME [lindex $first_record 1]]
        set capture_data_pin [get_property NAME [lindex $last_record 2]]
    }

    set budget_limited false
    if {
        $unscanned_adjacent_pair_count_upper_bound > 0
        || $segment_fallback_skipped_by_budget > 0
    } {
        set budget_limited true
    }
    set source_limited false
    set status complete
    set reason {}
    if {$budget_limited eq "true"} {
        set source_limited true
        set status budget_limited
        set reason budget_limited
    } elseif {$unresolved_branch_pair_count > 0} {
        set source_limited true
        set status partial_unresolved
        set reason unresolved_branch_pairs
    }

    set fields [list \
        branch_extraction_source {Vivado timing path adjacent pin pairs} \
        branch_extraction_branch_pair_scan_limit $branch_pair_scan_limit \
        branch_extraction_segment_fallback_limit $segment_fallback_limit \
        branch_extraction_adjacent_pair_count $adjacent_pair_count \
        branch_extraction_candidate_inter_cell_pair_count_known $candidate_inter_cell_pair_count_known \
        branch_extraction_candidate_inter_cell_pair_count $candidate_inter_cell_pair_count \
        branch_extraction_candidate_inter_cell_pair_count_seen $candidate_inter_cell_pair_count_seen \
        branch_extraction_branch_pairs_scanned $branch_pairs_scanned \
        branch_extraction_branch_pairs_skipped_by_budget_known $branch_pairs_skipped_by_budget_known \
        branch_extraction_branch_pairs_skipped_by_budget $branch_pairs_skipped_by_budget \
        branch_extraction_unscanned_adjacent_pair_count_upper_bound $unscanned_adjacent_pair_count_upper_bound \
        branch_extraction_segment_fallback_attempted_count $segment_fallback_attempted_count \
        branch_extraction_segment_fallback_skipped_by_budget $segment_fallback_skipped_by_budget \
        branch_extraction_resolved_immediate_count $resolved_immediate_count \
        branch_extraction_resolved_with_segments_count $resolved_with_segments_count \
        branch_extraction_unresolved_no_common_net_count $unresolved_no_common_net_count \
        branch_extraction_unresolved_branch_pair_count $unresolved_branch_pair_count \
        branch_extraction_resolved_branch_record_count [llength $records] \
        branch_extraction_emitted_branch_record_count [llength $records] \
        branch_extraction_source_limited $source_limited \
        branch_extraction_status $status \
        branch_extraction_reason $reason]

    return [dict create \
        records $records \
        first_data_source_pin $first_data_source_pin \
        capture_data_pin $capture_data_pin \
        fields $fields]
}

proc fpl26_feature_branch_records_for_path {
    pins
    {branch_pair_scan_limit 128}
    {segment_fallback_limit 16}
} {
    set extraction [fpl26_feature_branch_extraction_for_path \
        $pins $branch_pair_scan_limit $segment_fallback_limit]
    return [dict get $extraction records]
}

proc fpl26_feature_branch_net_names {branch_records} {
    set names {}
    foreach record $branch_records {
        set name [lindex $record 0]
        if {$name eq ""} {
            error "could not resolve selected branch net name"
        }
        lappend names $name
    }
    return [fpl26_feature_join_names $names]
}

proc fpl26_feature_branch_pin_names {branch_records source_or_sink} {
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
        lappend names $name
    }
    return [fpl26_feature_join_names $names]
}

proc fpl26_feature_first_branch_source_pin_name {branch_records} {
    if {[llength $branch_records] < 1} {
        return {}
    }
    return [get_property NAME [lindex [lindex $branch_records 0] 1]]
}

proc fpl26_feature_last_branch_sink_pin_name {branch_records} {
    if {[llength $branch_records] < 1} {
        return {}
    }
    return [get_property NAME [lindex [lindex $branch_records end] 2]]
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

proc fpl26_feature_replace_field {fields replace_key replace_value} {
    set result {}
    set replaced false
    foreach {key value} $fields {
        if {$key eq $replace_key} {
            lappend result $key $replace_value
            set replaced true
        } else {
            lappend result $key $value
        }
    }
    if {$replaced ne "true"} {
        lappend result $replace_key $replace_value
    }
    return $result
}

proc fpl26_feature_evidence_limit_fields {name limit observed_count emitted_count policy} {
    if {$observed_count < $emitted_count} {
        error "$name observed_count is less than emitted_count"
    }
    set omitted_count [expr {$observed_count - $emitted_count}]
    set complete true
    set truncated_by_cap false
    set reason {}
    if {$omitted_count > 0} {
        set complete false
        set truncated_by_cap true
        set reason truncated_by_cap
    }
    return [list \
        [format "evidence_limit_%s_limit" $name] $limit \
        [format "evidence_limit_%s_observed_count" $name] $observed_count \
        [format "evidence_limit_%s_emitted_count" $name] $emitted_count \
        [format "evidence_limit_%s_omitted_count" $name] $omitted_count \
        [format "evidence_limit_%s_complete" $name] $complete \
        [format "evidence_limit_%s_truncated_by_cap" $name] $truncated_by_cap \
        [format "evidence_limit_%s_policy" $name] $policy \
        [format "evidence_limit_%s_reason" $name] $reason]
}

proc fpl26_feature_optional_clock_skew {path} {
    set start_delay [fpl26_feature_safe_numeric_property $path STARTPOINT_CLOCK_DELAY]
    set endpoint_delay [fpl26_feature_safe_numeric_property $path ENDPOINT_CLOCK_DELAY]
    set pessimism [fpl26_feature_safe_numeric_property $path CLOCK_PESSIMISM]
    if {$start_delay eq "" || $endpoint_delay eq "" || $pessimism eq ""} {
        return {}
    }
    return [expr {double($endpoint_delay) - double($start_delay) + double($pessimism)}]
}

proc fpl26_feature_timing_path_fields {
    path_rank
    path
    {max_ordered_pins 1024}
    {max_ordered_cells 1024}
    {max_branch_records 1024}
    {branch_pair_scan_limit 128}
    {segment_fallback_limit 16}
} {
    set max_ordered_pins [fpl26_feature_validate_positive_integer max_ordered_pins $max_ordered_pins]
    set max_ordered_cells [fpl26_feature_validate_positive_integer max_ordered_cells $max_ordered_cells]
    set max_branch_records [fpl26_feature_validate_positive_integer max_branch_records $max_branch_records]
    set branch_pair_scan_limit [fpl26_feature_validate_positive_integer branch_pair_scan_limit $branch_pair_scan_limit]
    set segment_fallback_limit [fpl26_feature_validate_nonnegative_integer segment_fallback_limit $segment_fallback_limit]
    fpl26_feature_validate_path_properties $path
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
    if {![string is double -strict $datapath_delay_ns] || double($datapath_delay_ns) <= 0.0} {
        error "DATAPATH_DELAY must be positive for timing path export"
    }
    set net_delay_percent [expr {100.0 * double($net_delay_ns) / double($datapath_delay_ns)}]
    set logic_delay_percent [expr {100.0 * double($logic_delay_ns) / double($datapath_delay_ns)}]

    set branch_extraction [fpl26_feature_branch_extraction_for_path \
        $pins $branch_pair_scan_limit $segment_fallback_limit]
    set branch_records [dict get $branch_extraction records]
    set first_data_source_pin [dict get $branch_extraction first_data_source_pin]
    set capture_data_pin [dict get $branch_extraction capture_data_pin]
    set branch_extraction_fields [dict get $branch_extraction fields]
    set emitted_pins [fpl26_feature_limited_list $pins $max_ordered_pins]
    set emitted_cells [fpl26_feature_limited_list $cells $max_ordered_cells]
    set emitted_branch_records [fpl26_feature_limited_list $branch_records $max_branch_records]
    set branch_extraction_fields [fpl26_feature_replace_field \
        $branch_extraction_fields \
        branch_extraction_emitted_branch_record_count \
        [llength $emitted_branch_records]]
    set evidence_limit_fields [concat \
        [fpl26_feature_evidence_limit_fields ordered_pins \
            $max_ordered_pins [llength $pins] [llength $emitted_pins] \
            head_tail_sample_preserving_path_extremes] \
        [fpl26_feature_evidence_limit_fields ordered_cells \
            $max_ordered_cells [llength $cells] [llength $emitted_cells] \
            head_tail_sample_preserving_path_extremes] \
        [fpl26_feature_evidence_limit_fields branch_records \
            $max_branch_records [llength $branch_records] [llength $emitted_branch_records] \
            head_tail_sample_preserving_first_and_capture_branches]]
    return [concat [list \
        schema_version 1 \
        path_rank $path_rank \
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
        startpoint_clock [fpl26_feature_escape_name [fpl26_feature_safe_path_name_property $path STARTPOINT_CLOCK]] \
        endpoint_clock [fpl26_feature_escape_name [fpl26_feature_safe_path_name_property $path ENDPOINT_CLOCK]] \
        setup_clock_skew_ns [fpl26_feature_format_optional_number [fpl26_feature_optional_clock_skew $path]] \
        clock_uncertainty_ns [fpl26_feature_format_optional_number [fpl26_feature_safe_numeric_property $path CLOCK_UNCERTAINTY]] \
        clock_pessimism_ns [fpl26_feature_format_optional_number [fpl26_feature_safe_numeric_property $path CLOCK_PESSIMISM]] \
        ordered_pins [fpl26_feature_join_object_names $emitted_pins] \
        ordered_cells [fpl26_feature_join_object_names $emitted_cells] \
        ordered_nets [fpl26_feature_branch_net_names $emitted_branch_records] \
        net_source_pins [fpl26_feature_branch_pin_names $emitted_branch_records "source"] \
        net_sink_pins [fpl26_feature_branch_pin_names $emitted_branch_records "sink"] \
        first_data_source_pin [fpl26_feature_escape_name $first_data_source_pin] \
        capture_data_pin [fpl26_feature_escape_name $capture_data_pin]] \
        $branch_extraction_fields \
        $evidence_limit_fields]
}

proc fpl26_feature_emit_timing_path {
    path_rank
    path
    {max_ordered_pins 1024}
    {max_ordered_cells 1024}
    {max_branch_records 1024}
    {branch_pair_scan_limit 128}
    {segment_fallback_limit 16}
} {
    fpl26_feature_put_record FPL26_FEATURE_TIMING_PATH \
        [fpl26_feature_timing_path_fields \
            $path_rank $path $max_ordered_pins $max_ordered_cells $max_branch_records \
            $branch_pair_scan_limit $segment_fallback_limit]
}

proc fpl26_export_vivado_critical_paths {
    target_clock
    max_paths
    nworst
    {max_ordered_pins 1024}
    {max_ordered_cells 1024}
    {max_branch_records 1024}
    {branch_pair_scan_limit 128}
    {segment_fallback_limit 16}
} {
    set step validate_inputs
    if {[catch {
        if {$target_clock eq ""} {
            error "target_clock must be non-empty"
        }
        if {![string is integer -strict $max_paths] || $max_paths < 1} {
            error "max_paths must be a positive integer"
        }
        if {![string is integer -strict $nworst] || $nworst < 1} {
            error "nworst must be a positive integer"
        }
        set max_ordered_pins [fpl26_feature_validate_positive_integer max_ordered_pins $max_ordered_pins]
        set max_ordered_cells [fpl26_feature_validate_positive_integer max_ordered_cells $max_ordered_cells]
        set max_branch_records [fpl26_feature_validate_positive_integer max_branch_records $max_branch_records]
        set branch_pair_scan_limit [fpl26_feature_validate_positive_integer branch_pair_scan_limit $branch_pair_scan_limit]
        set segment_fallback_limit [fpl26_feature_validate_nonnegative_integer segment_fallback_limit $segment_fallback_limit]

        set step get_timing_paths
        set paths [get_timing_paths \
            -group $target_clock \
            -setup \
            -max_paths $max_paths \
            -nworst $nworst]
        set queried_path_count [llength $paths]
        if {$queried_path_count < 1} {
            error "no setup timing paths returned for target clock group"
        }

        fpl26_feature_reset_net_name_cache
        fpl26_feature_put_record FPL26_FEATURE_TIMING_EXPORT [list \
            schema_version 1 \
            status ok \
            target_clock $target_clock \
            source {Vivado get_timing_paths} \
            mode group \
            setup true \
            max_paths_requested $max_paths \
            nworst_requested $nworst \
            timing_path_max_ordered_pins $max_ordered_pins \
            timing_path_max_ordered_cells $max_ordered_cells \
            timing_path_max_branch_records $max_branch_records \
            timing_path_branch_pair_scan_limit $branch_pair_scan_limit \
            timing_path_segment_fallback_limit $segment_fallback_limit \
            queried_path_count $queried_path_count]

        set step emit_timing_paths
        set path_rank 0
        foreach path $paths {
            incr path_rank
            fpl26_feature_emit_timing_path \
                $path_rank $path $max_ordered_pins $max_ordered_cells $max_branch_records \
                $branch_pair_scan_limit $segment_fallback_limit
        }
    } message]} {
        fpl26_feature_error $step export_failed $message
        error $message
    }
}

proc fpl26_export_path_group_seed_pool {
    target_clock
    seed_pool_size
    seed_pool_nworst
    {max_ordered_pins 1024}
    {max_ordered_cells 1024}
    {max_branch_records 1024}
    {branch_pair_scan_limit 128}
    {segment_fallback_limit 16}
} {
    set step validate_inputs
    if {[catch {
        if {$target_clock eq ""} {
            error "target_clock must be non-empty"
        }
        set seed_pool_size [fpl26_feature_validate_positive_integer seed_pool_size $seed_pool_size]
        set seed_pool_nworst [fpl26_feature_validate_positive_integer seed_pool_nworst $seed_pool_nworst]
        set max_ordered_pins [fpl26_feature_validate_positive_integer max_ordered_pins $max_ordered_pins]
        set max_ordered_cells [fpl26_feature_validate_positive_integer max_ordered_cells $max_ordered_cells]
        set max_branch_records [fpl26_feature_validate_positive_integer max_branch_records $max_branch_records]
        set branch_pair_scan_limit [fpl26_feature_validate_positive_integer branch_pair_scan_limit $branch_pair_scan_limit]
        set segment_fallback_limit [fpl26_feature_validate_nonnegative_integer segment_fallback_limit $segment_fallback_limit]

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

        fpl26_feature_reset_net_name_cache
        fpl26_feature_put_record FPL26_PATH_GROUP_SEED_POOL_EXPORT [list \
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
            timing_path_max_ordered_cells $max_ordered_cells \
            timing_path_max_branch_records $max_branch_records \
            timing_path_branch_pair_scan_limit $branch_pair_scan_limit \
            timing_path_segment_fallback_limit $segment_fallback_limit \
            queried_path_count $queried_path_count \
            failing_path_count $queried_path_count \
            filtered_non_failing_path_count 0]

        set step emit_timing_paths
        set path_rank 0
        foreach path $seed_pool {
            incr path_rank
            fpl26_feature_emit_timing_path \
                $path_rank $path $max_ordered_pins $max_ordered_cells $max_branch_records \
                $branch_pair_scan_limit $segment_fallback_limit
        }
    } message]} {
        fpl26_feature_error $step export_failed $message
        error $message
    }
}

proc fpl26_feature_resolve_exact_pin {role pin_name} {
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

proc fpl26_feature_resolve_exact_pin_list {role pin_names require_non_empty} {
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
        lappend resolved [fpl26_feature_resolve_exact_pin $role $pin_name]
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

                set from_objects [fpl26_feature_resolve_exact_pin_list generated_path_group_from $from_names 1]
                set to_objects [fpl26_feature_resolve_exact_pin_list generated_path_group_to $to_names 1]
                set from_count [llength $from_objects]
                set to_count [llength $to_objects]

                if {$group_kind ne "exact_seed_boundary"} {
                    set through_objects [fpl26_feature_resolve_exact_emit_through_object $through_kind $through_name]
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

proc fpl26_feature_selector_timing_paths {analysis from_pin endpoint_pins max_paths nworst} {
    set command [list get_timing_paths -$analysis -from $from_pin]
    lappend command -to $endpoint_pins -max_paths $max_paths -nworst $nworst
    return [{*}$command]
}

proc fpl26_feature_emit_selector_setup_path {
    candidate_group_id
    path_rank
    path
    {max_ordered_pins 1024}
    {max_ordered_cells 1024}
    {max_branch_records 1024}
    {branch_pair_scan_limit 128}
    {segment_fallback_limit 16}
} {
    set fields [concat \
        [list candidate_group_id $candidate_group_id] \
        [fpl26_feature_timing_path_fields \
            $path_rank $path $max_ordered_pins $max_ordered_cells $max_branch_records \
            $branch_pair_scan_limit $segment_fallback_limit]]
    fpl26_feature_put_record FPL26_FEATURE_SELECTOR_SETUP_PATH $fields
}

proc fpl26_feature_emit_selector_hold {candidate_group_id hold_paths} {
    set queried_path_count [llength $hold_paths]
    if {$queried_path_count < 1} {
        fpl26_feature_put_record FPL26_FEATURE_SELECTOR_HOLD [list \
            schema_version 1 \
            status ok \
            candidate_group_id $candidate_group_id \
            source {Vivado hold query with same selector} \
            collected false \
            queried_path_count 0 \
            min_slack_ns {} \
            reason no_hold_paths_returned]
        return
    }
    set min_slack {}
    foreach path $hold_paths {
        if {[lsearch -exact [list_property $path] SLACK] < 0} {
            error "hold TIMING_PATH missing required property: SLACK"
        }
        set slack [get_property SLACK $path]
        if {![string is double -strict $slack]} {
            error "hold TIMING_PATH SLACK is not numeric"
        }
        if {$min_slack eq "" || double($slack) < double($min_slack)} {
            set min_slack $slack
        }
    }
    fpl26_feature_put_record FPL26_FEATURE_SELECTOR_HOLD [list \
        schema_version 1 \
        status ok \
        candidate_group_id $candidate_group_id \
        source {Vivado hold query with same selector} \
        collected true \
        queried_path_count $queried_path_count \
        min_slack_ns [format %.6f $min_slack] \
        reason {}]
}

proc fpl26_validate_candidate_selector {
    target_clock
    candidate_group_id
    timing_startpoint_pin
    timing_endpoint_pins
    max_paths
    nworst
    {max_ordered_pins 1024}
    {max_ordered_cells 1024}
    {max_branch_records 1024}
    {branch_pair_scan_limit 128}
    {segment_fallback_limit 16}
} {
    set step validate_inputs
    if {[catch {
        if {$target_clock eq ""} {
            error "target_clock must be non-empty"
        }
        if {$candidate_group_id eq ""} {
            error "candidate_group_id must be non-empty"
        }
        if {$timing_startpoint_pin eq ""} {
            error "timing_startpoint_pin must be non-empty"
        }
        if {![string is integer -strict $max_paths] || $max_paths < 1} {
            error "max_paths must be a positive integer"
        }
        if {![string is integer -strict $nworst] || $nworst < 1} {
            error "nworst must be a positive integer"
        }
        set max_ordered_pins [fpl26_feature_validate_positive_integer max_ordered_pins $max_ordered_pins]
        set max_ordered_cells [fpl26_feature_validate_positive_integer max_ordered_cells $max_ordered_cells]
        set max_branch_records [fpl26_feature_validate_positive_integer max_branch_records $max_branch_records]
        set branch_pair_scan_limit [fpl26_feature_validate_positive_integer branch_pair_scan_limit $branch_pair_scan_limit]
        set segment_fallback_limit [fpl26_feature_validate_nonnegative_integer segment_fallback_limit $segment_fallback_limit]

        set step resolve_selector_pins
        set from_pin [fpl26_feature_resolve_exact_pin timing_startpoint_pin $timing_startpoint_pin]
        set endpoint_pins [fpl26_feature_resolve_exact_pin_list timing_endpoint_pins $timing_endpoint_pins 1]

        set step query_setup_paths
        set setup_paths [fpl26_feature_selector_timing_paths setup $from_pin $endpoint_pins $max_paths $nworst]
        set queried_path_count [llength $setup_paths]
        foreach path $setup_paths {
            fpl26_feature_validate_path_properties $path
        }

        set step query_hold_paths
        set hold_paths [fpl26_feature_selector_timing_paths hold $from_pin $endpoint_pins $max_paths $nworst]

        set truncated_by_cap false
        if {$queried_path_count == $max_paths} {
            set truncated_by_cap true
        }
        fpl26_feature_reset_net_name_cache
        fpl26_feature_put_record FPL26_FEATURE_SELECTOR_VALIDATION [list \
            schema_version 1 \
            status ok \
            candidate_group_id $candidate_group_id \
            target_clock $target_clock \
            source {Vivado get_timing_paths} \
            setup true \
            max_paths_requested $max_paths \
            nworst_requested $nworst \
            timing_path_max_ordered_pins $max_ordered_pins \
            timing_path_max_ordered_cells $max_ordered_cells \
            timing_path_max_branch_records $max_branch_records \
            timing_path_branch_pair_scan_limit $branch_pair_scan_limit \
            timing_path_segment_fallback_limit $segment_fallback_limit \
            queried_path_count $queried_path_count \
            truncated_by_cap $truncated_by_cap]

        set step emit_setup_paths
        set path_rank 0
        foreach path $setup_paths {
            incr path_rank
            fpl26_feature_emit_selector_setup_path \
                $candidate_group_id $path_rank $path \
                $max_ordered_pins $max_ordered_cells $max_branch_records \
                $branch_pair_scan_limit $segment_fallback_limit
        }

        set step emit_hold_summary
        fpl26_feature_emit_selector_hold $candidate_group_id $hold_paths
    } message]} {
        fpl26_feature_selector_error $candidate_group_id $step selector_validation_failed $message
    }
}

proc fpl26_begin_generated_path_group_validation {target_clock max_paths nworst group_count} {
    if {$target_clock eq ""} {
        error "target_clock must be non-empty"
    }
    if {![string is integer -strict $max_paths] || $max_paths < 1} {
        error "max_paths must be a positive integer"
    }
    if {![string is integer -strict $nworst] || $nworst < 1} {
        error "nworst must be a positive integer"
    }
    if {![string is integer -strict $group_count] || $group_count < 0} {
        error "group_count must be a non-negative integer"
    }
    fpl26_feature_put_record FPL26_FEATURE_PATH_GROUP_EXPORT [list \
        schema_version 1 \
        status ok \
        target_clock $target_clock \
        source {Vivado group_path + report_timing -group} \
        max_paths_requested $max_paths \
        nworst_requested $nworst \
        group_count $group_count \
        cleanup_strategy group_path_default]
}

proc fpl26_feature_exact_path_groups {group_name} {
    set lookup_name [fpl26_feature_glob_escape $group_name]
    set matches [get_path_groups -quiet $lookup_name]
    set exact_path_groups [list]
    foreach path_group $matches {
        set path_group_name [fpl26_feature_object_or_value_name $path_group]
        if {$path_group_name eq $group_name} {
            lappend exact_path_groups $path_group
        }
    }
    return $exact_path_groups
}

proc fpl26_feature_path_group_setup_paths {path_group max_paths nworst} {
    return [get_timing_paths -group $path_group -setup -max_paths $max_paths -nworst $nworst]
}

proc fpl26_feature_path_group_command {mode group_name from_pin endpoint_pins} {
    if {$mode eq "create"} {
        set command [list group_path -name $group_name -from $from_pin]
    } elseif {$mode eq "default"} {
        set command [list group_path -default -from $from_pin]
    } else {
        error "unsupported path group command mode '$mode'"
    }
    lappend command -to $endpoint_pins
    return $command
}

proc fpl26_validate_generated_path_group {
    target_clock
    candidate_group_id
    generated_vivado_path_group_name
    timing_startpoint_pin
    timing_endpoint_pins
    max_paths
    nworst
} {
    set step validate_inputs
    set status ok
    set reason {}
    set message {}
    set created false
    set get_path_groups_exact_count 0
    set report_timing_group_succeeded false
    set report_timing_path_count {}
    set worst_slack_ns {}
    set cleanup_succeeded true
    set post_cleanup_exact_count {}
    set post_cleanup_path_count {}
    set from_pin {}
    set endpoint_pins {}
    set actual_group_path_from_pin {}

    if {[catch {
        if {$target_clock eq ""} {
            error "target_clock must be non-empty"
        }
        if {$candidate_group_id eq ""} {
            error "candidate_group_id must be non-empty"
        }
        if {$generated_vivado_path_group_name ne $candidate_group_id} {
            error "generated_vivado_path_group_name must equal candidate_group_id"
        }
        if {$timing_startpoint_pin eq ""} {
            error "timing_startpoint_pin must be non-empty"
        }
        if {![string is integer -strict $max_paths] || $max_paths < 1} {
            error "max_paths must be a positive integer"
        }
        if {![string is integer -strict $nworst] || $nworst < 1} {
            error "nworst must be a positive integer"
        }

        set step resolve_selector_pins
        set from_pin [fpl26_feature_resolve_exact_pin timing_startpoint_pin $timing_startpoint_pin]
        set endpoint_pins [fpl26_feature_resolve_exact_pin_list timing_endpoint_pins $timing_endpoint_pins 1]
        set actual_group_path_from_pin $timing_startpoint_pin

        set step check_existing_path_group
        set preexisting_groups [fpl26_feature_exact_path_groups $generated_vivado_path_group_name]
        if {[llength $preexisting_groups] > 0} {
            set preexisting_path_count 0
            foreach preexisting_group $preexisting_groups {
                set preexisting_path_count [expr {$preexisting_path_count + [llength [fpl26_feature_path_group_setup_paths $preexisting_group $max_paths $nworst]]}]
            }
            if {$preexisting_path_count > 0} {
                error [format "path group '%s' already exists with %d setup paths" $generated_vivado_path_group_name $preexisting_path_count]
            }
        }

        set step create_path_group
        set create_command [fpl26_feature_path_group_command create $generated_vivado_path_group_name $from_pin $endpoint_pins]
        if {[catch {{*}$create_command} create_message]} {
            error $create_message
        }
        set created true

        set step validate_path_group_presence
        set exact_groups [fpl26_feature_exact_path_groups $generated_vivado_path_group_name]
        set get_path_groups_exact_count [llength $exact_groups]
        if {$get_path_groups_exact_count != 1} {
            error [format "get_path_groups exact-name resolves to %d entries" $get_path_groups_exact_count]
        }
        set resolved_path_group [lindex $exact_groups 0]

        set step report_timing_group
        report_timing -group $resolved_path_group -max_paths $max_paths -nworst $nworst
        set report_timing_group_succeeded true

        set step query_group_paths
        set setup_paths [fpl26_feature_path_group_setup_paths $resolved_path_group $max_paths $nworst]
        set report_timing_path_count [llength $setup_paths]
        if {$report_timing_path_count < 1} {
            error "generated path group returned no setup timing paths"
        }
        foreach path $setup_paths {
            if {[lsearch -exact [list_property $path] SLACK] < 0} {
                error "path group TIMING_PATH missing required property: SLACK"
            }
            set slack [get_property SLACK $path]
            if {![string is double -strict $slack]} {
                error "path group TIMING_PATH SLACK is not numeric"
            }
            if {$worst_slack_ns eq "" || double($slack) < double($worst_slack_ns)} {
                set worst_slack_ns $slack
            }
        }
        set worst_slack_ns [format %.6f $worst_slack_ns]
    } caught_message]} {
        set status error
        set reason path_group_validation_failed
        set message $caught_message
    }

    if {$created eq "true"} {
        set cleanup_succeeded false
        if {[catch {
            set cleanup_command [fpl26_feature_path_group_command default $generated_vivado_path_group_name $from_pin $endpoint_pins]
            {*}$cleanup_command
            set post_cleanup_groups [fpl26_feature_exact_path_groups $generated_vivado_path_group_name]
            set post_cleanup_exact_count [llength $post_cleanup_groups]
            if {$post_cleanup_exact_count == 0} {
                set post_cleanup_path_count 0
                set cleanup_succeeded true
            } elseif {$post_cleanup_exact_count == 1} {
                set post_paths [fpl26_feature_path_group_setup_paths [lindex $post_cleanup_groups 0] $max_paths $nworst]
                set post_cleanup_path_count [llength $post_paths]
                if {$post_cleanup_path_count == 0} {
                    set cleanup_succeeded true
                }
            }
            if {$cleanup_succeeded ne "true"} {
                error [format "cleanup left %s exact path groups and %s setup paths" $post_cleanup_exact_count $post_cleanup_path_count]
            }
        } cleanup_message]} {
            set cleanup_succeeded false
            if {$status eq "ok"} {
                set status error
                set reason path_group_cleanup_failed
                set message $cleanup_message
                set step cleanup_path_group
            } else {
                append message " cleanup_failed: " $cleanup_message
            }
        }
    }

    fpl26_feature_put_record FPL26_FEATURE_PATH_GROUP_VALIDATION [list \
        schema_version 1 \
        status $status \
        candidate_group_id $candidate_group_id \
        generated_vivado_path_group_name $generated_vivado_path_group_name \
        target_clock $target_clock \
        source {Vivado group_path + report_timing -group} \
        max_paths_requested $max_paths \
        nworst_requested $nworst \
        cleanup_strategy group_path_default \
        actual_group_path_from_pin $actual_group_path_from_pin \
        created $created \
        get_path_groups_exact_count $get_path_groups_exact_count \
        report_timing_group_succeeded $report_timing_group_succeeded \
        report_timing_path_count $report_timing_path_count \
        worst_slack_ns $worst_slack_ns \
        cleanup_succeeded $cleanup_succeeded \
        post_cleanup_exact_count $post_cleanup_exact_count \
        post_cleanup_path_count $post_cleanup_path_count \
        step $step \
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

proc fpl26_feature_blocker_exact_filter {requested_name} {
    set escaped [string map [list "\\" "\\\\" "\"" "\\\""] $requested_name]
    return [format {NAME == "%s"} $escaped]
}

proc fpl26_feature_blocker_add_diagnostic {
    diagnostics_var
    candidate_group_id
    object_type
    name
    property
    reason
    message
} {
    upvar 1 $diagnostics_var diagnostics
    lappend diagnostics [list \
        $candidate_group_id \
        $object_type \
        $name \
        $property \
        $reason \
        $message]
}

proc fpl26_feature_blocker_resolve_cells {candidate_group_id cell_names diagnostics_var} {
    upvar 1 $diagnostics_var diagnostics
    set resolved {}
    foreach cell_name [fpl26_feature_unique_list $cell_names] {
        set filter [fpl26_feature_blocker_exact_filter $cell_name]
        if {[catch {set matches [get_cells -quiet -hierarchical -filter $filter]} message]} {
            fpl26_feature_blocker_add_diagnostic diagnostics \
                $candidate_group_id cell $cell_name {} cell_query_failed $message
            continue
        }
        set count [llength $matches]
        if {$count == 1} {
            lappend resolved [lindex $matches 0]
        } elseif {$count == 0} {
            fpl26_feature_blocker_add_diagnostic diagnostics \
                $candidate_group_id cell $cell_name {} cell_not_found {}
        } else {
            fpl26_feature_blocker_add_diagnostic diagnostics \
                $candidate_group_id cell $cell_name {} ambiguous_cell_name $count
        }
    }
    return $resolved
}

proc fpl26_feature_blocker_resolve_nets {candidate_group_id net_names diagnostics_var} {
    upvar 1 $diagnostics_var diagnostics
    set resolved {}
    foreach net_name [fpl26_feature_unique_list $net_names] {
        set filter [fpl26_feature_blocker_exact_filter $net_name]
        if {[catch {set matches [get_nets -quiet -hierarchical -filter $filter]} message]} {
            fpl26_feature_blocker_add_diagnostic diagnostics \
                $candidate_group_id net $net_name {} net_query_failed $message
            continue
        }
        set count [llength $matches]
        if {$count == 1} {
            lappend resolved [lindex $matches 0]
        } elseif {$count == 0} {
            fpl26_feature_blocker_add_diagnostic diagnostics \
                $candidate_group_id net $net_name {} net_not_found {}
        } else {
            fpl26_feature_blocker_add_diagnostic diagnostics \
                $candidate_group_id net $net_name {} ambiguous_net_name $count
        }
    }
    return $resolved
}

proc fpl26_feature_blocker_object_name {object fallback_name} {
    if {[catch {set name [get_property NAME $object]}]} {
        return $fallback_name
    }
    if {$name eq ""} {
        return $fallback_name
    }
    return $name
}

proc fpl26_feature_blocker_property {
    candidate_group_id
    object_type
    object_name
    object
    property
    diagnostics_var
} {
    upvar 1 $diagnostics_var diagnostics
    if {[catch {set value [get_property $property $object]} message]} {
        fpl26_feature_blocker_add_diagnostic diagnostics \
            $candidate_group_id $object_type $object_name $property property_query_failed $message
        return {}
    }
    return $value
}

proc fpl26_feature_blocker_bool_true {value} {
    set normalized [string tolower [string trim $value]]
    return [expr {$normalized eq "1" || $normalized eq "true" || $normalized eq "yes"}]
}

proc fpl26_feature_blocker_lut_size {ref_name primitive_type} {
    set combined [string toupper [format "%s %s" $ref_name $primitive_type]]
    if {[regexp {LUT([1-6])} $combined -> lut_size]} {
        return $lut_size
    }
    return 0
}

proc fpl26_feature_blocker_join_list {values} {
    set separator [format %c 31]
    return [join [lsort -unique $values] $separator]
}

proc fpl26_feature_blocker_emit_diagnostics {diagnostics} {
    foreach diagnostic $diagnostics {
        lassign $diagnostic candidate_group_id object_type name property reason message
        fpl26_feature_put_record FPL26_FEATURE_BLOCKER_DIAGNOSTIC [list \
            schema_version 1 \
            candidate_group_id $candidate_group_id \
            object_type $object_type \
            name $name \
            property $property \
            reason $reason \
            message $message]
    }
}

proc fpl26_collect_vivado_congestion_report {} {
    if {[catch {set report_text [report_design_analysis -congestion -return_string]} message]} {
        fpl26_feature_put_record FPL26_FEATURE_CONGESTION_REPORT_ERROR [list \
            schema_version 1 \
            status error \
            reason report_failed \
            message $message]
        return
    }
    fpl26_feature_put_record FPL26_FEATURE_CONGESTION_REPORT [list \
        schema_version 1 \
        status ok \
        source {report_design_analysis -congestion}]
    puts FPL26_FEATURE_CONGESTION_REPORT_BEGIN
    puts $report_text
    puts FPL26_FEATURE_CONGESTION_REPORT_END
}

proc fpl26_collect_candidate_group_blockers {group_specs} {
    set step validate_inputs
    if {[catch {
        if {[llength $group_specs] < 1} {
            error "group_specs must contain at least one candidate group"
        }
        foreach group_spec $group_specs {
            set step parse_group_spec
            if {[llength $group_spec] != 3} {
                error "each group spec must be {candidate_group_id cells nets}"
            }
            lassign $group_spec candidate_group_id cell_names net_names
            if {$candidate_group_id eq ""} {
                error "candidate_group_id must be non-empty"
            }
            set diagnostics {}
            set unique_cells [fpl26_feature_unique_list $cell_names]
            set unique_nets [fpl26_feature_unique_list $net_names]
            set step resolve_group_objects
            set cells [fpl26_feature_blocker_resolve_cells $candidate_group_id $unique_cells diagnostics]
            set nets [fpl26_feature_blocker_resolve_nets $candidate_group_id $unique_nets diagnostics]

            set dont_touch_cells 0
            set lock_pins_luts 0
            set loc_fixed_cells 0
            set bel_fixed_cells 0
            set lut_cells 0
            array set lut_hist {lut1 0 lut2 0 lut3 0 lut4 0 lut5 0 lut6 0}
            set step collect_cell_properties
            foreach cell $cells {
                set cell_name [fpl26_feature_blocker_object_name $cell {}]
                set dont_touch [fpl26_feature_blocker_property \
                    $candidate_group_id cell $cell_name $cell DONT_TOUCH diagnostics]
                if {[fpl26_feature_blocker_bool_true $dont_touch]} {
                    incr dont_touch_cells
                }
                set is_loc_fixed [fpl26_feature_blocker_property \
                    $candidate_group_id cell $cell_name $cell IS_LOC_FIXED diagnostics]
                if {[fpl26_feature_blocker_bool_true $is_loc_fixed]} {
                    incr loc_fixed_cells
                }
                set is_bel_fixed [fpl26_feature_blocker_property \
                    $candidate_group_id cell $cell_name $cell IS_BEL_FIXED diagnostics]
                if {[fpl26_feature_blocker_bool_true $is_bel_fixed]} {
                    incr bel_fixed_cells
                }
                set ref_name [fpl26_feature_blocker_property \
                    $candidate_group_id cell $cell_name $cell REF_NAME diagnostics]
                set primitive_type [fpl26_feature_blocker_property \
                    $candidate_group_id cell $cell_name $cell PRIMITIVE_TYPE diagnostics]
                set lut_size [fpl26_feature_blocker_lut_size $ref_name $primitive_type]
                if {$lut_size >= 1 && $lut_size <= 6} {
                    incr lut_cells
                    incr lut_hist(lut$lut_size)
                    set lock_pins [fpl26_feature_blocker_property \
                        $candidate_group_id cell $cell_name $cell LOCK_PINS diagnostics]
                    if {[string trim $lock_pins] ne ""} {
                        incr lock_pins_luts
                    }
                }
            }

            set mark_debug_nets 0
            set step collect_net_properties
            foreach net $nets {
                set net_name [fpl26_feature_blocker_object_name $net {}]
                set mark_debug [fpl26_feature_blocker_property \
                    $candidate_group_id net $net_name $net MARK_DEBUG diagnostics]
                if {[fpl26_feature_blocker_bool_true $mark_debug]} {
                    incr mark_debug_nets
                }
            }

            set lut_histogram [join [list \
                lut1:$lut_hist(lut1) \
                lut2:$lut_hist(lut2) \
                lut3:$lut_hist(lut3) \
                lut4:$lut_hist(lut4) \
                lut5:$lut_hist(lut5) \
                lut6:$lut_hist(lut6)] ","]
            set pblocks_collected false
            set pblocks_overlapped {}
            set pblock_overlap_reason pblock_overlap_query_not_collected

            fpl26_feature_put_record FPL26_FEATURE_BLOCKERS [list \
                schema_version 1 \
                status ok \
                candidate_group_id $candidate_group_id \
                source {Vivado properties + RapidWright object metadata} \
                input_cell_count [llength $unique_cells] \
                resolved_cell_count [llength $cells] \
                unresolved_cell_count [expr {[llength $unique_cells] - [llength $cells]}] \
                input_net_count [llength $unique_nets] \
                resolved_net_count [llength $nets] \
                unresolved_net_count [expr {[llength $unique_nets] - [llength $nets]}] \
                dont_touch_cells $dont_touch_cells \
                mark_debug_nets $mark_debug_nets \
                lock_pins_luts $lock_pins_luts \
                loc_fixed_cells $loc_fixed_cells \
                bel_fixed_cells $bel_fixed_cells \
                lut_cells $lut_cells \
                lut_input_size_histogram $lut_histogram \
                pblocks_collected $pblocks_collected \
                pblocks_overlapped [fpl26_feature_blocker_join_list $pblocks_overlapped] \
                pblock_overlap_reason $pblock_overlap_reason]
            fpl26_feature_blocker_emit_diagnostics $diagnostics
        }
    } message]} {
        fpl26_feature_put_record FPL26_FEATURE_BLOCKER_ERROR [list \
            schema_version 1 \
            status error \
            step $step \
            reason blocker_collection_failed \
            message $message]
        error $message
    }
}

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

proc fpl26_feature_branch_net_for_pair {source_pin sink_pin} {
    set source_names [fpl26_feature_net_name_candidates_for_pin $source_pin 0]
    set sink_names [fpl26_feature_net_name_candidates_for_pin $sink_pin 0]
    set common_immediate_names [fpl26_feature_common_net_names $source_names $sink_names]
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

    set source_segments [fpl26_feature_net_name_candidates_for_pin $source_pin 1]
    set sink_segments [fpl26_feature_net_name_candidates_for_pin $sink_pin 1]
    set common_names [fpl26_feature_common_net_names $source_segments $sink_segments]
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

proc fpl26_feature_branch_records_for_path {pins} {
    set records {}
    set pin_count [llength $pins]
    for {set index 0} {$index < ($pin_count - 1)} {incr index} {
        set pin_a [lindex $pins $index]
        set pin_b [lindex $pins [expr {$index + 1}]]
        if {[fpl26_feature_pin_cell_name $pin_a] ne [fpl26_feature_pin_cell_name $pin_b]} {
            set pair [fpl26_feature_oriented_branch_pair $pin_a $pin_b]
            set source_pin [lindex $pair 0]
            set sink_pin [lindex $pair 1]
            set net_name [fpl26_feature_branch_net_for_pair $source_pin $sink_pin]
            lappend records [list $net_name $source_pin $sink_pin]
        }
    }
    return $records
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

proc fpl26_feature_optional_clock_skew {path} {
    set start_delay [fpl26_feature_safe_numeric_property $path STARTPOINT_CLOCK_DELAY]
    set endpoint_delay [fpl26_feature_safe_numeric_property $path ENDPOINT_CLOCK_DELAY]
    set pessimism [fpl26_feature_safe_numeric_property $path CLOCK_PESSIMISM]
    if {$start_delay eq "" || $endpoint_delay eq "" || $pessimism eq ""} {
        return {}
    }
    return [expr {double($endpoint_delay) - double($start_delay) + double($pessimism)}]
}

proc fpl26_feature_timing_path_fields {path_rank path} {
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

    set branch_records [fpl26_feature_branch_records_for_path $pins]
    set first_data_source_pin [fpl26_feature_first_branch_source_pin_name $branch_records]
    set capture_data_pin [fpl26_feature_last_branch_sink_pin_name $branch_records]
    return [list \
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
        ordered_pins [fpl26_feature_join_object_names $pins] \
        ordered_cells [fpl26_feature_join_object_names $cells] \
        ordered_nets [fpl26_feature_branch_net_names $branch_records] \
        net_source_pins [fpl26_feature_branch_pin_names $branch_records "source"] \
        net_sink_pins [fpl26_feature_branch_pin_names $branch_records "sink"] \
        first_data_source_pin [fpl26_feature_escape_name $first_data_source_pin] \
        capture_data_pin [fpl26_feature_escape_name $capture_data_pin]]
}

proc fpl26_feature_emit_timing_path {path_rank path} {
    fpl26_feature_put_record FPL26_FEATURE_TIMING_PATH \
        [fpl26_feature_timing_path_fields $path_rank $path]
}

proc fpl26_export_vivado_critical_paths {target_clock max_paths nworst} {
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
            queried_path_count $queried_path_count]

        set step emit_timing_paths
        set path_rank 0
        foreach path $paths {
            incr path_rank
            fpl26_feature_emit_timing_path $path_rank $path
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
    set matches [get_pins -quiet [list $pin_name]]
    set count [llength $matches]
    if {$count != 1} {
        error "$role exact pin resolution count was $count for pin '$pin_name'"
    }
    return [lindex $matches 0]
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

proc fpl26_feature_selector_timing_paths {analysis from_pin through_pins endpoint_pins max_paths nworst} {
    set command [list get_timing_paths -$analysis -from $from_pin]
    foreach through_pin $through_pins {
        lappend command -through $through_pin
    }
    lappend command -to $endpoint_pins -max_paths $max_paths -nworst $nworst
    return [{*}$command]
}

proc fpl26_feature_emit_selector_setup_path {candidate_group_id path_rank path} {
    set fields [concat \
        [list candidate_group_id $candidate_group_id] \
        [fpl26_feature_timing_path_fields $path_rank $path]]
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
    first_data_source_pin
    through_data_pins
    timing_endpoint_pins
    max_paths
    nworst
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
        if {$first_data_source_pin eq ""} {
            error "first_data_source_pin must be non-empty"
        }
        if {![string is integer -strict $max_paths] || $max_paths < 1} {
            error "max_paths must be a positive integer"
        }
        if {![string is integer -strict $nworst] || $nworst < 1} {
            error "nworst must be a positive integer"
        }

        set step resolve_selector_pins
        set from_pin [fpl26_feature_resolve_exact_pin first_data_source_pin $first_data_source_pin]
        set through_pins [fpl26_feature_resolve_exact_pin_list through_data_pins $through_data_pins 0]
        set endpoint_pins [fpl26_feature_resolve_exact_pin_list timing_endpoint_pins $timing_endpoint_pins 1]

        set step query_setup_paths
        set setup_paths [fpl26_feature_selector_timing_paths setup $from_pin $through_pins $endpoint_pins $max_paths $nworst]
        set queried_path_count [llength $setup_paths]
        foreach path $setup_paths {
            fpl26_feature_validate_path_properties $path
        }

        set step query_hold_paths
        set hold_paths [fpl26_feature_selector_timing_paths hold $from_pin $through_pins $endpoint_pins $max_paths $nworst]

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
            queried_path_count $queried_path_count \
            truncated_by_cap $truncated_by_cap]

        set step emit_setup_paths
        set path_rank 0
        foreach path $setup_paths {
            incr path_rank
            fpl26_feature_emit_selector_setup_path $candidate_group_id $path_rank $path
        }

        set step emit_hold_summary
        fpl26_feature_emit_selector_hold $candidate_group_id $hold_paths
    } message]} {
        fpl26_feature_selector_error $candidate_group_id $step selector_validation_failed $message
    }
}

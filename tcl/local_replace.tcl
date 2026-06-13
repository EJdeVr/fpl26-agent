proc fpl26_lr_value {value} {
    set output {}
    foreach char [split [format "%s" $value] {}] {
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

proc fpl26_lr_record {name fields} {
    set parts [list $name]
    foreach {key value} $fields {
        lappend parts [format "%s=%s" $key [fpl26_lr_value $value]]
    }
    puts [join $parts " "]
    flush stdout
}

proc fpl26_lr_timed {name body} {
    set start_ms [clock milliseconds]
    set status [catch {uplevel 1 $body} result options]
    set elapsed_ms [expr {[clock milliseconds] - $start_ms}]
    if {$status == 0} {
        fpl26_lr_record FPL26_LOCAL_REPLACE_STEP [list step $name status ok runtime_ms $elapsed_ms]
        return $result
    }
    fpl26_lr_record FPL26_LOCAL_REPLACE_STEP [list step $name status error runtime_ms $elapsed_ms message $result]
    return -options $options $result
}

proc fpl26_lr_prop {object prop_name} {
    if {[catch {get_property $prop_name $object} value]} {
        return {}
    }
    return $value
}

proc fpl26_lr_bool_prop {object prop_name} {
    set value [string tolower [fpl26_lr_prop $object $prop_name]]
    return [expr {$value in {1 true yes on}}]
}

proc fpl26_lr_exact_filter {name} {
    set escaped [string map {\\ \\\\ \" \\\"} $name]
    return [format {NAME == "%s"} $escaped]
}

proc fpl26_lr_read_names {path} {
    if {![file exists $path]} {
        error "scope file does not exist: $path"
    }
    set handle [open $path r]
    set data [read $handle]
    close $handle
    set result {}
    array set seen {}
    foreach line [split $data "\n"] {
        set value [string trim $line]
        if {$value ne "" && ![string match "#*" $value] && ![info exists seen($value)]} {
            set seen($value) 1
            lappend result $value
        }
    }
    return $result
}

proc fpl26_lr_resolve_exact_cells {names} {
    set result {}
    set missing {}
    foreach name $names {
        set matches [get_cells -quiet -hierarchical -filter [fpl26_lr_exact_filter $name]]
        if {[llength $matches] != 1} {
            lappend missing $name
        } else {
            lappend result [lindex $matches 0]
        }
    }
    if {[llength $missing] > 0} {
        error "move cells did not resolve exactly: [join $missing {|}]"
    }
    return $result
}

proc fpl26_lr_resolve_exact_nets {names} {
    set result {}
    set missing {}
    foreach name $names {
        set matches [get_nets -quiet -hierarchical -filter [fpl26_lr_exact_filter $name]]
        if {[llength $matches] != 1} {
            lappend missing $name
        } else {
            lappend result [lindex $matches 0]
        }
    }
    if {[llength $missing] > 0} {
        error "ripup nets did not resolve exactly: [join $missing {|}]"
    }
    return $result
}

proc fpl26_lr_collection_names_join {objects} {
    set names {}
    foreach object $objects {
        set name [fpl26_lr_prop $object NAME]
        if {$name ne ""} {
            lappend names $name
        }
    }
    return [join $names "|"]
}

proc fpl26_lr_collection_difference_by_name {all_objects remove_objects} {
    array set remove_names {}
    foreach object $remove_objects {
        set name [fpl26_lr_prop $object NAME]
        if {$name ne ""} {
            set remove_names($name) 1
        }
    }
    set result {}
    foreach object $all_objects {
        set name [fpl26_lr_prop $object NAME]
        if {$name ne "" && ![info exists remove_names($name)]} {
            lappend result $object
        }
    }
    return $result
}

proc fpl26_lr_cells_with_bool_prop {cells prop_name expected} {
    set result {}
    foreach cell $cells {
        if {[fpl26_lr_bool_prop $cell $prop_name] == $expected} {
            lappend result $cell
        }
    }
    return $result
}

proc fpl26_lr_emit_metric {stage clock_name} {
    set clocks [get_clocks -quiet $clock_name]
    if {[llength $clocks] < 1} {
        error "clock '$clock_name' did not resolve"
    }
    set paths [get_timing_paths -setup -from $clocks -to $clocks -nworst 1 -max_paths 1]
    if {[llength $paths] < 1} {
        error "no contest-clock setup path"
    }
    set path [lindex $paths 0]
    set period_ns [get_property REQUIREMENT $path]
    set slack_ns [get_property SLACK $path]
    set fmax_mhz [expr {1000.0 / ($period_ns - $slack_ns)}]
    set group [get_property GROUP $path]
    fpl26_lr_record FPL26_LOCAL_REPLACE_METRIC [list \
        stage $stage \
        clock_name $clock_name \
        period_ns [format %.6f $period_ns] \
        wns_ns [format %.6f $slack_ns] \
        fmax_mhz [format %.6f $fmax_mhz] \
        path_group $group]
}

proc fpl26_lr_route_status_clean {route_status_file} {
    if {![file exists $route_status_file]} {
        error "route status report was not written: $route_status_file"
    }
    set handle [open $route_status_file r]
    set data [read $handle]
    close $handle
    if {![regexp {# of nets with routing errors\.+\s*:\s*0\s*:} $data]} {
        error "route status is not clean; see $route_status_file"
    }
}

proc fpl26_lr_route {route_mode ripup_nets} {
    if {$route_mode eq "eco_default"} {
        route_design -eco
    } elseif {$route_mode eq "eco_quick"} {
        route_design -eco -directive Quick
    } elseif {$route_mode eq "full_default"} {
        route_design -directive Default
    } elseif {$route_mode eq "full_explore"} {
        route_design -directive Explore
    } elseif {$route_mode eq "full_no_timing_relaxation"} {
        route_design -directive NoTimingRelaxation
    } elseif {$route_mode eq "full_higher_delay_cost"} {
        route_design -directive HigherDelayCost
    } elseif {$route_mode eq "selected_nets_delay"} {
        foreach net $ripup_nets {
            route_design -nets $net -delay
        }
    } elseif {$route_mode eq "selected_nets_auto_delay"} {
        route_design -nets $ripup_nets -auto_delay
    } else {
        error "unsupported local-replace route mode: $route_mode"
    }
}

proc fpl26_local_replace_apply_scope {output_dir clock_name move_cells_file ripup_nets_file max_move_cells max_ripup_nets placement_directive route_mode} {
    file mkdir $output_dir
    fpl26_lr_emit_metric before_local_replace_tcl $clock_name

    set move_cell_names [fpl26_lr_read_names $move_cells_file]
    set ripup_net_names [fpl26_lr_read_names $ripup_nets_file]
    if {[llength $move_cell_names] < 1} {
        error "scope has no move cells"
    }
    if {[llength $ripup_net_names] < 1} {
        error "scope has no ripup nets"
    }
    if {[llength $move_cell_names] > $max_move_cells} {
        error "scope has too many move cells: [llength $move_cell_names] > $max_move_cells"
    }
    if {[llength $ripup_net_names] > $max_ripup_nets} {
        error "scope has too many ripup nets: [llength $ripup_net_names] > $max_ripup_nets"
    }
    if {$route_mode eq "selected_nets_auto_delay" && [llength $ripup_net_names] >= 100} {
        error "selected_nets_auto_delay requires fewer than 100 ripup nets"
    }

    set move_cells [fpl26_lr_timed resolve_move_cells {
        fpl26_lr_resolve_exact_cells $move_cell_names
    }]
    set ripup_nets [fpl26_lr_timed resolve_ripup_nets {
        fpl26_lr_resolve_exact_nets $ripup_net_names
    }]

    fpl26_lr_record FPL26_LOCAL_REPLACE_SCOPE [list \
        scope_source worker_files \
        move_cell_count [llength $move_cells] \
        ripup_net_count [llength $ripup_nets] \
        max_move_cells $max_move_cells \
        max_ripup_nets $max_ripup_nets \
        placement_directive $placement_directive \
        route_mode $route_mode \
        move_cells [fpl26_lr_collection_names_join $move_cells] \
        ripup_nets [fpl26_lr_collection_names_join $ripup_nets]]

    set all_cells [get_cells -hierarchical]
    set fixed_cells [fpl26_lr_collection_difference_by_name $all_cells $move_cells]
    set newly_loc_fixed [fpl26_lr_cells_with_bool_prop $fixed_cells IS_LOC_FIXED 0]

    fpl26_lr_timed freeze_non_scope_cells {
        if {[llength $newly_loc_fixed] > 0} {
            set_property IS_LOC_FIXED true $newly_loc_fixed
        }
    }

    if {[catch {
        fpl26_lr_timed unroute_scope {
            route_design -unroute -nets $ripup_nets
        }
        fpl26_lr_timed unplace_scope {
            unplace_cell $move_cells
        }
        fpl26_lr_timed place_scope {
            place_design -directive $placement_directive
        }
        fpl26_lr_timed route_scope {
            fpl26_lr_route $route_mode $ripup_nets
        }
        fpl26_lr_timed finalize_route {
            route_design -finalize
        }
    } caught options]} {
        catch {
            if {[llength $newly_loc_fixed] > 0} {
                set_property IS_LOC_FIXED false $newly_loc_fixed
            }
        }
        return -options $options $caught
    }

    fpl26_lr_timed restore_fixed_state {
        if {[llength $newly_loc_fixed] > 0} {
            set_property IS_LOC_FIXED false $newly_loc_fixed
        }
    }

    set route_status_file [file join $output_dir route_status_after_local_replace.rpt]
    fpl26_lr_timed report_after_local {
        report_route_status -file $route_status_file
        report_timing_summary -no_detailed_paths -file [file join $output_dir timing_after_local_replace.rpt]
    }
    fpl26_lr_timed verify_route_status {
        fpl26_lr_route_status_clean $route_status_file
    }
    fpl26_lr_emit_metric after_local_replace $clock_name
    fpl26_lr_record FPL26_LOCAL_REPLACE_DONE [list status ok]
}

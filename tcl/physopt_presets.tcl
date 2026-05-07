proc fpl26_physopt_status_value {value} {
    set output {}
    foreach char [split [format "%s" $value] {}] {
        scan $char %c code
        if {
            ($code >= 48 && $code <= 57)
            || ($code >= 65 && $code <= 90)
            || ($code >= 97 && $code <= 122)
            || $char in {. _ - / : |}
        } {
            append output $char
        } else {
            append output %[format %02X $code]
        }
    }
    return $output
}

proc fpl26_physopt_put_record {record_name fields} {
    set parts [list $record_name]
    foreach {key value} $fields {
        lappend parts [format {%s=%s} $key [fpl26_physopt_status_value $value]]
    }
    puts [join $parts { }]
}

proc fpl26_physopt_error {preset_name physopt_mode path_group reason message} {
    fpl26_physopt_put_record FPL26_PHYSOPT_PRESET_ERROR [list \
        schema_version 1 status error preset $preset_name physopt_mode $physopt_mode \
        path_group $path_group reason $reason message $message]
}

proc fpl26_physopt_glob_escape {value} {
    return [string map {\\ \\\\ * \\* ? \\? [ \\[ ] \\]} [format "%s" $value]]
}

proc fpl26_physopt_filter_exact_path_groups {path_groups requested_name exact_var} {
    upvar 1 $exact_var exact_path_groups
    set exact_path_groups [list]
    foreach path_group $path_groups {
        if {$path_group eq $requested_name} {
            lappend exact_path_groups $path_group
        }
    }
}

proc fpl26_physopt_resolve_path_group {path_group resolved_var reason_var message_var} {
    upvar 1 $resolved_var resolved_path_group
    upvar 1 $reason_var error_reason
    upvar 1 $message_var error_message
    set resolved_path_group [list]
    if {$path_group eq "none" || $path_group eq ""} {
        set error_reason invalid_path_group
        set error_message "path group is required for scoped physopt"
        return 0
    }
    set lookup_name [fpl26_physopt_glob_escape $path_group]
    if {[catch {get_path_groups -quiet $lookup_name} path_group_matches]} {
        set error_reason path_group_lookup_failed
        set error_message $path_group_matches
        return 0
    }
    fpl26_physopt_filter_exact_path_groups $path_group_matches $path_group exact_path_groups
    if {[llength $exact_path_groups] == 0} {
        set error_reason unresolved_path_group_exact
        set error_message [format "path group exact-name resolves to 0 entries from %d candidates: %s" [llength $path_group_matches] $path_group]
        return 0
    }
    if {[llength $exact_path_groups] != 1} {
        set error_reason ambiguous_path_group_exact
        set error_message [format "path group exact-name resolves to %d entries from %d candidates: %s" [llength $exact_path_groups] [llength $path_group_matches] $path_group]
        return 0
    }
    set resolved_path_group [lindex $exact_path_groups 0]
    return 1
}

proc fpl26_physopt_preset {preset_name physopt_mode path_group} {
    set message {}
    set reason {}
    set options [list]

    if {$preset_name eq "physopt.runtime"} {
        if {$physopt_mode eq "scoped_routing_opt"} {
            if {![fpl26_physopt_resolve_path_group $path_group resolved_path_group reason message]} {
                fpl26_physopt_error $preset_name $physopt_mode $path_group $reason $message
                return
            }
            set options [list -routing_opt -path_groups $resolved_path_group]
        } else {
            fpl26_physopt_error $preset_name $physopt_mode $path_group invalid_physopt_mode "unsupported runtime physopt mode"
            return
        }
    } elseif {$preset_name eq "physopt.explore"} {
        if {$physopt_mode eq "scoped_placement_routing_opt"} {
            if {![fpl26_physopt_resolve_path_group $path_group resolved_path_group reason message]} {
                fpl26_physopt_error $preset_name $physopt_mode $path_group $reason $message
                return
            }
            set options [list -placement_opt -routing_opt -path_groups $resolved_path_group]
        } else {
            fpl26_physopt_error $preset_name $physopt_mode $path_group invalid_physopt_mode "unsupported explore physopt mode"
            return
        }
    } else {
        fpl26_physopt_error $preset_name $physopt_mode $path_group invalid_preset "unsupported physopt preset"
        return
    }

    if {[catch {phys_opt_design {*}$options} message]} {
        fpl26_physopt_error $preset_name $physopt_mode $path_group physopt_command_failed $message
        return
    }

    fpl26_physopt_put_record FPL26_PHYSOPT_PRESET [list \
        schema_version 1 status ok preset $preset_name physopt_mode $physopt_mode \
        path_group $path_group options [join $options {|}]]
}

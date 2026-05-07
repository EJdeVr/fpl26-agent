proc fpl26_route_repair_status_value {value} {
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

proc fpl26_route_repair_put_record {record_name fields} {
    set parts [list $record_name]
    foreach {key value} $fields {
        lappend parts [format {%s=%s} $key [fpl26_route_repair_status_value $value]]
    }
    puts [join $parts { }]
}

proc fpl26_route_repair_error {repair_mode reason message net_names pin_names command} {
    fpl26_route_repair_put_record FPL26_ROUTE_REPAIR_ERROR [list \
        schema_version 1 status error repair_mode $repair_mode \
        reason $reason message $message nets [join $net_names {|}] \
        pins [join $pin_names {|}] command $command]
}

proc fpl26_route_repair_glob_escape {value} {
    return [string map {\\ \\\\ * \\* ? \\? [ \\[ ] \\]} [format "%s" $value]]
}

proc fpl26_route_repair_filter_exact_names {objects requested_name exact_var} {
    upvar 1 $exact_var exact_objects
    set exact_objects [list]
    foreach object $objects {
        set object_name [get_property NAME $object]
        if {$object_name eq $requested_name} {
            lappend exact_objects $object
        }
    }
}

proc fpl26_route_repair_exact_name_filter {requested_name} {
    set escaped_name [string map {\\ \\\\ \" \\\"} [format "%s" $requested_name]]
    return [format {NAME == "%s"} $escaped_name]
}

proc fpl26_route_repair_hierarchical_nets_by_name {net_name} {
    set exact_filter [fpl26_route_repair_exact_name_filter $net_name]
    return [get_nets -quiet -hierarchical -filter $exact_filter]
}

proc fpl26_route_repair_hierarchical_pins_by_name {pin_name} {
    set exact_filter [fpl26_route_repair_exact_name_filter $pin_name]
    return [get_pins -quiet -hierarchical -filter $exact_filter]
}

proc fpl26_route_repair_resolve_nets {net_names resolved_var reason_var error_var} {
    upvar 1 $resolved_var resolved_nets
    upvar 1 $reason_var error_reason
    upvar 1 $error_var error_message
    set resolved_nets [list]
    foreach net_name $net_names {
        set lookup_name [fpl26_route_repair_glob_escape $net_name]
        set objects [get_nets -quiet $lookup_name]
        fpl26_route_repair_filter_exact_names $objects $net_name exact_objects
        if {[llength $exact_objects] == 0} {
            set objects [fpl26_route_repair_hierarchical_nets_by_name $net_name]
            fpl26_route_repair_filter_exact_names $objects $net_name exact_objects
        }
        if {[llength $exact_objects] == 0} {
            set error_reason unresolved_net_exact
            set error_message [format "net exact-name resolves to 0 objects from %d candidates: %s" [llength $objects] $net_name]
            return 0
        }
        if {[llength $exact_objects] != 1} {
            set error_reason ambiguous_net_exact
            set error_message [format "net exact-name resolves to %d objects from %d candidates: %s" [llength $exact_objects] [llength $objects] $net_name]
            return 0
        }
        lappend resolved_nets {*}$exact_objects
    }
    return 1
}

proc fpl26_route_repair_resolve_pins {pin_names resolved_var reason_var error_var} {
    upvar 1 $resolved_var resolved_pins
    upvar 1 $reason_var error_reason
    upvar 1 $error_var error_message
    set resolved_pins [list]
    foreach pin_name $pin_names {
        set lookup_name [fpl26_route_repair_glob_escape $pin_name]
        set objects [get_pins -quiet $lookup_name]
        fpl26_route_repair_filter_exact_names $objects $pin_name exact_objects
        if {[llength $exact_objects] == 0} {
            set objects [fpl26_route_repair_hierarchical_pins_by_name $pin_name]
            fpl26_route_repair_filter_exact_names $objects $pin_name exact_objects
        }
        if {[llength $exact_objects] == 0} {
            set error_reason unresolved_pin_exact
            set error_message [format "pin exact-name resolves to 0 objects from %d candidates: %s" [llength $objects] $pin_name]
            return 0
        }
        if {[llength $exact_objects] != 1} {
            set error_reason ambiguous_pin_exact
            set error_message [format "pin exact-name resolves to %d objects from %d candidates: %s" [llength $exact_objects] [llength $objects] $pin_name]
            return 0
        }
        lappend resolved_pins {*}$exact_objects
    }
    return 1
}

proc fpl26_route_repair_bool {value} {
    return [expr {$value in {1 true TRUE True yes YES Yes}}]
}

proc fpl26_route_repair_route_status {fields_var} {
    upvar 1 $fields_var fields
    set fields [list]
    foreach check {PLACED_FULLY ROUTED_FULLY PARTIALLY_ROUTED ERRORS_IN_ROUTES} {
        if {[catch {report_route_status -boolean_check $check} value]} {
            set fields [list route_status_error $value]
            return 0
        }
        set route_value($check) [fpl26_route_repair_bool $value]
        lappend fields [string tolower $check] $route_value($check)
    }
    return [expr {
        $route_value(PLACED_FULLY)
        && $route_value(ROUTED_FULLY)
        && !$route_value(PARTIALLY_ROUTED)
        && !$route_value(ERRORS_IN_ROUTES)
    }]
}

proc fpl26_route_repair {repair_mode net_names pin_names} {
    if {$repair_mode ni {targeted_nets_auto_delay targeted_nets_delay}} {
        fpl26_route_repair_error $repair_mode invalid_repair_mode "unsupported route repair mode" $net_names $pin_names none
        return
    }
    if {[llength [lsort -unique $net_names]] != [llength $net_names]} {
        fpl26_route_repair_error $repair_mode duplicate_scope "duplicate net supplied" $net_names $pin_names none
        return
    }
    if {[llength [lsort -unique $pin_names]] != [llength $pin_names]} {
        fpl26_route_repair_error $repair_mode duplicate_scope "duplicate pin supplied" $net_names $pin_names none
        return
    }

    set message {}
    set reason {}
    set command {}
    if {![fpl26_route_repair_resolve_nets $net_names resolved_nets reason message]} {
        fpl26_route_repair_error $repair_mode $reason $message $net_names $pin_names none
        return
    }
    if {![fpl26_route_repair_resolve_pins $pin_names resolved_pins reason message]} {
        fpl26_route_repair_error $repair_mode $reason $message $net_names $pin_names none
        return
    }

    if {[llength $resolved_nets] == 0 || [llength $resolved_pins] != 0} {
        fpl26_route_repair_error $repair_mode invalid_net_scope "$repair_mode requires nets only" $net_names $pin_names none
        return
    }

    if {$repair_mode eq "targeted_nets_auto_delay"} {
        set command "route_design -nets <resolved_nets> -auto_delay"
        if {[catch {route_design -nets $resolved_nets -auto_delay} message]} {
            fpl26_route_repair_error $repair_mode route_command_failed $message $net_names $pin_names $command
            return
        }
    } elseif {$repair_mode eq "targeted_nets_delay"} {
        foreach net $resolved_nets {
            set one_net [list $net]
            set command "route_design -nets <one_net> -delay"
            if {[catch {route_design -nets $one_net -delay} message]} {
                fpl26_route_repair_error $repair_mode route_command_failed $message $net_names $pin_names $command
                return
            }
        }
    }

    set route_status_fields [list]
    if {![fpl26_route_repair_route_status route_status_fields]} {
        fpl26_route_repair_error $repair_mode route_not_clean [join $route_status_fields {|}] $net_names $pin_names $command
        return
    }

    fpl26_route_repair_put_record FPL26_ROUTE_REPAIR [list \
        schema_version 1 status ok repair_mode $repair_mode \
        net_count [llength $resolved_nets] pin_count [llength $resolved_pins] \
        nets [join $net_names {|}] pins [join $pin_names {|}] command $command \
        route_status [join $route_status_fields {|}]]
}

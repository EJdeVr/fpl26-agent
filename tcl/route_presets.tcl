proc fpl26_route_status_value {value} {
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

proc fpl26_route_put_record {record_name fields} {
    set parts [list $record_name]
    foreach {key value} $fields {
        lappend parts [format {%s=%s} $key [fpl26_route_status_value $value]]
    }
    puts [join $parts { }]
}

proc fpl26_route_error {preset_name route_mode reason message net_names pin_names} {
    fpl26_route_put_record FPL26_ROUTE_PRESET_ERROR [list \
        schema_version 1 status error preset $preset_name route_mode $route_mode \
        reason $reason message $message nets [join $net_names {|}] pins [join $pin_names {|}]]
}

proc fpl26_route_filter_exact_names {objects requested_name exact_var} {
    upvar 1 $exact_var exact_objects
    set exact_objects [list]
    foreach object $objects {
        set object_name [get_property NAME $object]
        if {$object_name eq $requested_name} {
            lappend exact_objects $object
        }
    }
}

proc fpl26_route_resolve_nets {net_names resolved_var reason_var error_var} {
    upvar 1 $resolved_var resolved_nets
    upvar 1 $reason_var error_reason
    upvar 1 $error_var error_message
    set resolved_nets [list]
    foreach net_name $net_names {
        set objects [get_nets -quiet $net_name]
        fpl26_route_filter_exact_names $objects $net_name exact_objects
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

proc fpl26_route_resolve_pins {pin_names resolved_var reason_var error_var} {
    upvar 1 $resolved_var resolved_pins
    upvar 1 $reason_var error_reason
    upvar 1 $error_var error_message
    set resolved_pins [list]
    foreach pin_name $pin_names {
        set objects [get_pins -quiet $pin_name]
        fpl26_route_filter_exact_names $objects $pin_name exact_objects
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

proc fpl26_route_preset {preset_name route_mode net_names pin_names route_directive} {
    if {$preset_name ni {reroute.hot_branch reroute.shared_subpath}} {
        fpl26_route_error $preset_name $route_mode invalid_preset "unsupported route preset" $net_names $pin_names
        return
    }
    if {$route_mode ne "targeted"} {
        fpl26_route_error $preset_name $route_mode invalid_route_mode "unsupported route mode" $net_names $pin_names
        return
    }
    if {$route_directive ne "Default"} {
        fpl26_route_error $preset_name $route_mode invalid_route_directive "unsupported route directive" $net_names $pin_names
        return
    }
    if {[llength $net_names] == 0 && [llength $pin_names] == 0} {
        fpl26_route_error $preset_name $route_mode empty_scope "no nets or pins supplied" $net_names $pin_names
        return
    }
    if {[llength [lsort -unique $net_names]] != [llength $net_names]} {
        fpl26_route_error $preset_name $route_mode duplicate_scope "duplicate net supplied" $net_names $pin_names
        return
    }
    if {[llength [lsort -unique $pin_names]] != [llength $pin_names]} {
        fpl26_route_error $preset_name $route_mode duplicate_scope "duplicate pin supplied" $net_names $pin_names
        return
    }

    set message {}
    set reason {}
    if {![fpl26_route_resolve_nets $net_names resolved_nets reason message]} {
        fpl26_route_error $preset_name $route_mode $reason $message $net_names $pin_names
        return
    }
    if {![fpl26_route_resolve_pins $pin_names resolved_pins reason message]} {
        fpl26_route_error $preset_name $route_mode $reason $message $net_names $pin_names
        return
    }

    set selected_count [expr {[llength $resolved_nets] + [llength $resolved_pins]}]
    if {$selected_count == 0} {
        fpl26_route_error $preset_name $route_mode empty_scope "resolved scope is empty" $net_names $pin_names
        return
    }

    if {[llength $resolved_nets] > 0} {
        if {[catch {route_design -unroute -nets $resolved_nets} message]} {
            fpl26_route_error $preset_name $route_mode unroute_command_failed $message $net_names $pin_names
            return
        }
        if {[catch {route_design -nets $resolved_nets} message]} {
            fpl26_route_error $preset_name $route_mode route_command_failed $message $net_names $pin_names
            return
        }
    }
    if {[llength $resolved_pins] > 0} {
        if {[catch {route_design -unroute -pins $resolved_pins} message]} {
            fpl26_route_error $preset_name $route_mode unroute_command_failed $message $net_names $pin_names
            return
        }
        if {[catch {route_design -pins $resolved_pins} message]} {
            fpl26_route_error $preset_name $route_mode route_command_failed $message $net_names $pin_names
            return
        }
    }

    fpl26_route_put_record FPL26_ROUTE_PRESET [list \
        schema_version 1 status ok preset $preset_name route_mode $route_mode \
        route_directive $route_directive net_count [llength $resolved_nets] \
        pin_count [llength $resolved_pins] nets [join $net_names {|}] \
        pins [join $pin_names {|}] steps unroute_selected_scope|route_selected_scope]
}

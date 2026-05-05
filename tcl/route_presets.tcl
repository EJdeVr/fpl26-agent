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

proc fpl26_route_resolve_nets {net_names resolved_var error_var} {
    upvar 1 $resolved_var resolved_nets
    upvar 1 $error_var error_message
    set resolved_nets [list]
    foreach net_name $net_names {
        set objects [get_nets -quiet $net_name]
        if {[llength $objects] != 1} {
            set error_message [format "net resolves to %d objects: %s" [llength $objects] $net_name]
            return 0
        }
        lappend resolved_nets {*}$objects
    }
    return 1
}

proc fpl26_route_resolve_pins {pin_names resolved_var error_var} {
    upvar 1 $resolved_var resolved_pins
    upvar 1 $error_var error_message
    set resolved_pins [list]
    foreach pin_name $pin_names {
        set objects [get_pins -quiet $pin_name]
        if {[llength $objects] != 1} {
            set error_message [format "pin resolves to %d objects: %s" [llength $objects] $pin_name]
            return 0
        }
        lappend resolved_pins {*}$objects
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
    if {![fpl26_route_resolve_nets $net_names resolved_nets message]} {
        fpl26_route_error $preset_name $route_mode unresolved_net $message $net_names $pin_names
        return
    }
    if {![fpl26_route_resolve_pins $pin_names resolved_pins message]} {
        fpl26_route_error $preset_name $route_mode unresolved_pin $message $net_names $pin_names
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

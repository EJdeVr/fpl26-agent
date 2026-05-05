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

proc fpl26_route_bool {value} {
    set normalized [string tolower [string trim [format "%s" $value]]]
    if {$normalized in {"1" "true" "yes"}} {
        return 1
    }
    return 0
}

proc fpl26_route_glob_escape {value} {
    return [string map {\\ \\\\ * \\* ? \\? [ \\[ ] \\]} [format "%s" $value]]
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
        set lookup_name [fpl26_route_glob_escape $net_name]
        set objects [get_nets -quiet $lookup_name]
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
        set lookup_name [fpl26_route_glob_escape $pin_name]
        set objects [get_pins -quiet $lookup_name]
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

proc fpl26_route_property_truthy {object property_name} {
    if {[catch {get_property $property_name $object} value]} {
        return 0
    }
    if {[llength $value] == 0} {
        return 0
    }
    set text [string tolower [string trim [format "%s" $value]]]
    return [expr {$text ni {"" "0" "false" "no"}}]
}

proc fpl26_route_static_name {net_name} {
    set normalized [string tolower [string trim [format "%s" $net_name]]]
    return [expr {$normalized in {"<const0>" "<const1>" "const0" "const1" "global_logic0" "global_logic1" "gnd" "vcc"}}]
}

proc fpl26_route_check_net_mutable {net reason_var message_var} {
    upvar 1 $reason_var error_reason
    upvar 1 $message_var error_message
    set net_name [get_property NAME $net]
    if {[fpl26_route_static_name $net_name] || [fpl26_route_property_truthy $net IS_STATIC]} {
        set error_reason static_net
        set error_message [format "static net rejected before mutation: %s" $net_name]
        return 0
    }
    if {[fpl26_route_property_truthy $net IS_CLOCK] || [fpl26_route_property_truthy $net IS_GLOBAL_CLOCK]} {
        set error_reason clock_net
        set error_message [format "clock net rejected before mutation: %s" $net_name]
        return 0
    }
    if {[fpl26_route_property_truthy $net IS_ROUTE_FIXED] || [fpl26_route_property_truthy $net FIXED_ROUTE]} {
        set error_reason fixed_route_net
        set error_message [format "fixed-route net rejected before mutation: %s" $net_name]
        return 0
    }
    return 1
}

proc fpl26_route_check_nets_mutable {nets reason_var message_var} {
    upvar 1 $reason_var error_reason
    upvar 1 $message_var error_message
    foreach net $nets {
        if {![fpl26_route_check_net_mutable $net error_reason error_message]} {
            return 0
        }
    }
    return 1
}

proc fpl26_route_check_pins_mutable {pins reason_var message_var} {
    upvar 1 $reason_var error_reason
    upvar 1 $message_var error_message
    foreach pin $pins {
        set pin_nets [get_nets -quiet -segments -of_objects $pin]
        if {[llength $pin_nets] == 0} {
            set error_reason unresolved_pin_net
            set error_message [format "pin has no resolved net before mutation: %s" [get_property NAME $pin]]
            return 0
        }
        foreach net $pin_nets {
            if {![fpl26_route_check_net_mutable $net error_reason error_message]} {
                return 0
            }
        }
    }
    return 1
}

proc fpl26_route_net_sink_count {net count_var reason_var message_var} {
    upvar 1 $count_var sink_count
    upvar 1 $reason_var error_reason
    upvar 1 $message_var error_message
    if {[catch {get_pins -quiet -of_objects $net -filter {DIRECTION == IN}} sink_pins]} {
        set error_reason net_sink_query_failed
        set error_message [format "net sink pin query failed before mutation: %s" $sink_pins]
        return 0
    }
    set sink_count [llength $sink_pins]
    return 1
}

proc fpl26_route_check_nets_single_sink {nets reason_var message_var} {
    upvar 1 $reason_var error_reason
    upvar 1 $message_var error_message
    foreach net $nets {
        if {![fpl26_route_net_sink_count $net sink_count error_reason error_message]} {
            return 0
        }
        if {$sink_count != 1} {
            set error_reason multisink_net_requires_pin_scope
            set error_message [format "whole-net delay reroute requires exactly one sink pin, got %d for %s" $sink_count [get_property NAME $net]]
            return 0
        }
    }
    return 1
}

proc fpl26_route_require_partial_routing {reason_var message_var} {
    upvar 1 $reason_var error_reason
    upvar 1 $message_var error_message
    if {[catch {report_route_status -boolean_check PARTIALLY_ROUTED} partially_routed]} {
        set error_reason route_status_failed
        set error_message [format "partial-route status query failed: %s" $partially_routed]
        return 0
    }
    if {![fpl26_route_bool $partially_routed]} {
        set error_reason preserve_repair_requires_partial_routing
        set error_message "preserve runtime repair is allowed only after PARTIALLY_ROUTED is true"
        return 0
    }
    return 1
}

proc fpl26_route_preset {preset_name route_mode net_names pin_names route_directive} {
    if {$preset_name ni {reroute.hot_branch reroute.shared_subpath}} {
        fpl26_route_error $preset_name $route_mode invalid_preset "unsupported route preset" $net_names $pin_names
        return
    }
    if {$route_mode ni {pin_auto_delay net_delay_individual preserve_runtime_repair}} {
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
    if {![fpl26_route_check_nets_mutable $resolved_nets reason message]} {
        fpl26_route_error $preset_name $route_mode $reason $message $net_names $pin_names
        return
    }
    if {![fpl26_route_check_pins_mutable $resolved_pins reason message]} {
        fpl26_route_error $preset_name $route_mode $reason $message $net_names $pin_names
        return
    }

    set steps {}
    if {$route_mode eq "pin_auto_delay"} {
        if {[llength $resolved_pins] == 0 || [llength $resolved_nets] != 0} {
            fpl26_route_error $preset_name $route_mode invalid_pin_scope "pin_auto_delay requires pins only" $net_names $pin_names
            return
        }
        foreach pin $resolved_pins {
            set one_pin [list $pin]
            if {[catch {route_design -unroute -pins $one_pin} message]} {
                fpl26_route_error $preset_name $route_mode unroute_command_failed $message $net_names $pin_names
                return
            }
            if {[catch {route_design -pins $one_pin -auto_delay} message]} {
                fpl26_route_error $preset_name $route_mode route_command_failed $message $net_names $pin_names
                return
            }
        }
        set steps unroute_selected_pins|route_selected_pins_auto_delay
    } elseif {$route_mode eq "net_delay_individual"} {
        if {[llength $resolved_nets] == 0 || [llength $resolved_pins] != 0} {
            fpl26_route_error $preset_name $route_mode invalid_net_scope "net_delay_individual requires nets only" $net_names $pin_names
            return
        }
        if {![fpl26_route_check_nets_single_sink $resolved_nets reason message]} {
            fpl26_route_error $preset_name $route_mode $reason $message $net_names $pin_names
            return
        }
        foreach net $resolved_nets {
            set one_net [list $net]
            if {[catch {route_design -unroute -nets $one_net} message]} {
                fpl26_route_error $preset_name $route_mode unroute_command_failed $message $net_names $pin_names
                return
            }
            if {[catch {route_design -nets $one_net -delay} message]} {
                fpl26_route_error $preset_name $route_mode route_command_failed $message $net_names $pin_names
                return
            }
        }
        set steps unroute_each_net|route_each_net_delay
    } elseif {$route_mode eq "preserve_runtime_repair"} {
        if {![fpl26_route_require_partial_routing reason message]} {
            fpl26_route_error $preset_name $route_mode $reason $message $net_names $pin_names
            return
        }
        if {[catch {route_design -preserve -directive RuntimeOptimized} message]} {
            fpl26_route_error $preset_name $route_mode preserve_runtime_repair_failed $message $net_names $pin_names
            return
        }
        set steps check_partial_route_status|preserve_runtime_repair
    }

    fpl26_route_put_record FPL26_ROUTE_PRESET [list \
        schema_version 1 status ok preset $preset_name route_mode $route_mode \
        route_directive $route_directive net_count [llength $resolved_nets] \
        pin_count [llength $resolved_pins] nets [join $net_names {|}] \
        pins [join $pin_names {|}] steps $steps]
}

proc fpl26_rr_now_ms {} {
    return [clock milliseconds]
}

proc fpl26_rr_escape {value} {
    return [string map {% %25 " " %20 "\n" %0A "\r" %0D "\t" %09 "=" %3D} $value]
}

proc fpl26_rr_record {kind args} {
    set parts [list]
    foreach {key value} $args {
        lappend parts "${key}=[fpl26_rr_escape $value]"
    }
    puts "FPL26_RIPUP_ROUTE_REPAIR_${kind} [join $parts { }]"
    flush stdout
}

proc fpl26_rr_timed {step body} {
    set started [fpl26_rr_now_ms]
    set code [catch {uplevel 1 $body} result options]
    set elapsed [expr {[fpl26_rr_now_ms] - $started}]
    if {$code == 0} {
        fpl26_rr_record STEP step $step status ok runtime_ms $elapsed
        return $result
    }
    fpl26_rr_record STEP step $step status error runtime_ms $elapsed message $result
    return -options $options $result
}

proc fpl26_rr_glob_escape {value} {
    return [string map {\\ \\\\ * \\* ? \\? [ \\[ ] \\]} [format "%s" $value]]
}

proc fpl26_rr_exact_name_filter {requested_name} {
    set escaped_name [string map {\\ \\\\ \" \\\"} [format "%s" $requested_name]]
    return [format {NAME == "%s"} $escaped_name]
}

proc fpl26_rr_filter_exact_names {objects requested_name exact_var} {
    upvar 1 $exact_var exact_objects
    set exact_objects [list]
    foreach object $objects {
        if {[get_property NAME $object] eq $requested_name} {
            lappend exact_objects $object
        }
    }
}

proc fpl26_rr_hierarchical_nets_by_name {net_name} {
    return [get_nets -quiet -hierarchical -filter [fpl26_rr_exact_name_filter $net_name]]
}

proc fpl26_rr_resolve_nets {net_names resolved_var} {
    upvar 1 $resolved_var resolved_nets
    set resolved_nets [list]
    foreach net_name $net_names {
        set objects [get_nets -quiet [fpl26_rr_glob_escape $net_name]]
        fpl26_rr_filter_exact_names $objects $net_name exact_objects
        if {[llength $exact_objects] == 0} {
            set objects [fpl26_rr_hierarchical_nets_by_name $net_name]
            fpl26_rr_filter_exact_names $objects $net_name exact_objects
        }
        if {[llength $exact_objects] == 0} {
            error "net exact-name resolves to 0 objects from [llength $objects] candidates: $net_name"
        }
        if {[llength $exact_objects] != 1} {
            error "net exact-name resolves to [llength $exact_objects] objects from [llength $objects] candidates: $net_name"
        }
        lappend resolved_nets {*}$exact_objects
    }
}

proc fpl26_rr_verify_route_status {stage} {
    set status [report_route_status -return_string]
    set lowered [string tolower $status]
    if {[regexp -nocase {# of nets with routing errors[. ]*:[ \t]*([0-9]+)} $status -> errors]} {
        if {$errors != 0} {
            error "$stage route status has routing errors: $status"
        }
    }
    foreach token {"unrouted" "partially routed" "conflict"} {
        if {[string first $token $lowered] >= 0} {
            error "$stage route status is not clean: $status"
        }
    }
}

proc fpl26_ripup_route_repair {route_mode net_names} {
    if {$route_mode ni {"selected_nets_delay" "full_default" "full_no_timing_relaxation" "full_higher_delay_cost" "full_explore"}} {
        error "unsupported route mode: $route_mode"
    }
    if {[llength $net_names] == 0} {
        error "ripup route repair requires at least one net"
    }
    if {[llength [lsort -unique $net_names]] != [llength $net_names]} {
        error "duplicate net supplied to ripup route repair"
    }
    fpl26_rr_resolve_nets $net_names ripup_nets
    fpl26_rr_record SCOPE route_mode $route_mode ripup_net_count [llength $ripup_nets]
    fpl26_rr_timed route_status_before {report_route_status}
    fpl26_rr_timed unroute_selected_nets {route_design -unroute -nets $ripup_nets}
    if {$route_mode eq "selected_nets_delay"} {
        fpl26_rr_timed route_selected_nets_delay {route_design -delay -nets $ripup_nets}
    } elseif {$route_mode eq "full_default"} {
        fpl26_rr_timed route_full_default {route_design -directive Default}
    } elseif {$route_mode eq "full_no_timing_relaxation"} {
        fpl26_rr_timed route_full_no_timing_relaxation {route_design -directive NoTimingRelaxation}
    } elseif {$route_mode eq "full_higher_delay_cost"} {
        fpl26_rr_timed route_full_higher_delay_cost {route_design -directive HigherDelayCost}
    } elseif {$route_mode eq "full_explore"} {
        fpl26_rr_timed route_full_explore {route_design -directive Explore}
    }
    fpl26_rr_timed finalize_route {route_design -finalize}
    fpl26_rr_timed route_status_after {report_route_status}
    fpl26_rr_timed verify_route_status {fpl26_rr_verify_route_status after_ripup_route_repair}
    fpl26_rr_record DONE status ok
}

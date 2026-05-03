proc fpl26_bool {value} {
    set normalized [string tolower [string trim $value]]
    if {$normalized in {"1" "true" "yes"}} {
        return 1
    }
    return 0
}

proc fpl26_extract_first_number {text patterns} {
    foreach pattern $patterns {
        if {[regexp -nocase $pattern $text -> number]} {
            return $number
        }
    }
    return "NA"
}

proc fpl26_error_token {text} {
    set token [string trim $text]
    regsub -all {[^A-Za-z0-9_.:-]+} $token "_" token
    if {$token eq ""} {
        return "unknown"
    }
    return $token
}

proc fpl26_fast_gate_error {stage message} {
    set safe_stage [fpl26_error_token $stage]
    set safe_message [fpl26_error_token $message]
    puts [format "FPL26_FAST_GATE_ERROR schema_version=1 stage=%s message=%s" $safe_stage $safe_message]
    error "FPL26_FAST_GATE_ERROR stage=$safe_stage message=$safe_message"
}

proc fpl26_fast_gate {} {
    set route_ok 0
    foreach check {PLACED_FULLY ROUTED_FULLY PARTIALLY_ROUTED ERRORS_IN_ROUTES} {
        set status [catch {report_route_status -boolean_check $check} value]
        if {$status != 0} {
            fpl26_fast_gate_error route "report_route_status_$check:$value"
        }
        set route_value($check) [fpl26_bool $value]
    }
    set route_ok [expr {
        $route_value(PLACED_FULLY)
        && $route_value(ROUTED_FULLY)
        && !$route_value(PARTIALLY_ROUTED)
        && !$route_value(ERRORS_IN_ROUTES)
    }]

    set hold_ok 0
    set hold_wns_ns "NA"
    set hold_status [catch {get_timing_paths -hold -max_paths 1 -nworst 1 -sort_by slack} hold_paths]
    if {$hold_status != 0} {
        fpl26_fast_gate_error hold "get_timing_paths_hold:$hold_paths"
    }
    if {[llength $hold_paths] == 0} {
        fpl26_fast_gate_error hold "no_hold_timing_path_found"
    }
    set slack_status [catch {get_property SLACK [lindex $hold_paths 0]} hold_wns_ns]
    if {$slack_status != 0} {
        fpl26_fast_gate_error hold "get_property_SLACK:$hold_wns_ns"
    }
    if {![string is double -strict $hold_wns_ns]} {
        fpl26_fast_gate_error hold "invalid_hold_slack:$hold_wns_ns"
    }
    if {$hold_wns_ns >= 0.0} {
        set hold_ok 1
    }

    set pulse_width_ok 0
    set pulse_width_violations "NA"
    set pulse_status [catch {report_pulse_width -return_string} pulse_report]
    if {$pulse_status != 0} {
        fpl26_fast_gate_error pulse_width "report_pulse_width:$pulse_report"
    }
    set pulse_width_violations [fpl26_extract_first_number $pulse_report {
        {([0-9]+)[^0-9]+pulse[^0-9]+width[^0-9]+violation}
        {violations[^0-9]*([0-9]+)}
    }]
    if {$pulse_width_violations eq "NA"} {
        if {![regexp -nocase {violat|fail} $pulse_report]} {
            set pulse_width_violations 0
        }
    }
    if {![string is integer -strict $pulse_width_violations]} {
        fpl26_fast_gate_error pulse_width "unparseable_pulse_width_report"
    }
    if {$pulse_width_violations == 0} {
        set pulse_width_ok 1
    }

    puts [format "FPL26_FAST_GATE schema_version=1 route_ok=%d hold_ok=%d pulse_width_ok=%d hold_wns_ns=%s pulse_width_violations=%s" $route_ok $hold_ok $pulse_width_ok $hold_wns_ns $pulse_width_violations]
}

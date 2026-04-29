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

proc fpl26_fast_gate {} {
    set route_ok 0
    set route_status [catch {report_route_status -boolean_check} route_value]
    if {$route_status == 0} {
        set route_ok [fpl26_bool $route_value]
    }

    set hold_ok 0
    set hold_wns_ns "NA"
    set hold_status [catch {report_timing_summary -hold -return_string} hold_report]
    if {$hold_status == 0} {
        set hold_wns_ns [fpl26_extract_first_number $hold_report {
            {Worst Hold Slack[^-+0-9]*([-+]?[0-9]*\.?[0-9]+)}
            {WHS[^-+0-9]*([-+]?[0-9]*\.?[0-9]+)}
        }]
        if {$hold_wns_ns ne "NA" && $hold_wns_ns >= 0.0} {
            set hold_ok 1
        }
    }

    set pulse_width_ok 0
    set pulse_width_violations "NA"
    set pulse_status [catch {report_pulse_width -return_string} pulse_report]
    if {$pulse_status == 0} {
        set pulse_width_violations [fpl26_extract_first_number $pulse_report {
            {([0-9]+)[^0-9]+pulse[^0-9]+width[^0-9]+violation}
            {violations[^0-9]*([0-9]+)}
        }]
        if {$pulse_width_violations eq "NA"} {
            if {![regexp -nocase {violat|fail} $pulse_report]} {
                set pulse_width_violations 0
            }
        }
        if {$pulse_width_violations ne "NA" && $pulse_width_violations == 0} {
            set pulse_width_ok 1
        }
    }

    puts [format "FPL26_FAST_GATE schema_version=1 route_ok=%d hold_ok=%d pulse_width_ok=%d hold_wns_ns=%s pulse_width_violations=%s" $route_ok $hold_ok $pulse_width_ok $hold_wns_ns $pulse_width_violations]
}

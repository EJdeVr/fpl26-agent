proc fpl26_query_contest_clock {clock_name} {
    set clocks [get_clocks -quiet $clock_name]
    set clock_count [llength $clocks]
    if {$clock_count < 1} {
        puts "FPL26_CONTEST_CLOCK_ERROR reason=clock_resolution clock_name=$clock_name count=$clock_count"
        error "contest clock must resolve to at least one clock"
    }

    set paths [get_timing_paths -setup -from $clocks -to $clocks -nworst 1 -max_paths 1]
    if {[llength $paths] < 1} {
        puts "FPL26_CONTEST_CLOCK_ERROR reason=no_timing_path clock_name=$clock_name count=0"
        error "no setup timing path found for contest clock"
    }

    set path [lindex $paths 0]
    set period_ns [get_property REQUIREMENT $path]
    set slack_ns [get_property SLACK $path]
    set fmax_mhz [expr {1000.0 / ($period_ns - $slack_ns)}]
    set path_group [get_property GROUP $path]
    puts [format "FPL26_CONTEST_CLOCK schema_version=1 clock_name=%s clock_count=%d period_ns=%.6f wns_ns=%.6f fmax_mhz=%.6f path_group=%s" $clock_name $clock_count $period_ns $slack_ns $fmax_mhz $path_group]
}

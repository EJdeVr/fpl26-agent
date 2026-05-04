proc fpl26_physopt_sanitize {value} {
    set text [format "%s" $value]
    return [string map [list "\n" " " "\r" " " "\t" " "] $text]
}

proc fpl26_physopt_error {preset_name directive reason message} {
    puts [format "FPL26_PHYSOPT_PRESET_ERROR schema_version=1 status=error preset=%s directive=%s reason=%s message={%s}" \
        [fpl26_physopt_sanitize $preset_name] \
        [fpl26_physopt_sanitize $directive] \
        [fpl26_physopt_sanitize $reason] \
        [fpl26_physopt_sanitize $message]]
}

proc fpl26_physopt_preset {preset_name directive} {
    array set allowed_directive {
        physopt.runtime RuntimeOptimized
        physopt.explore Explore
    }

    if {![info exists allowed_directive($preset_name)]} {
        fpl26_physopt_error $preset_name $directive invalid_preset "unsupported physopt preset"
        return
    }

    set expected_directive $allowed_directive($preset_name)
    if {$directive ne $expected_directive} {
        fpl26_physopt_error $preset_name $directive invalid_directive "directive does not match preset"
        return
    }

    set options [list -directive $directive]
    if {[catch {phys_opt_design {*}$options} message]} {
        fpl26_physopt_error $preset_name $directive physopt_command_failed $message
        return
    }

    puts [format "FPL26_PHYSOPT_PRESET schema_version=1 status=ok preset=%s directive=%s options=-directive|%s" \
        [fpl26_physopt_sanitize $preset_name] \
        [fpl26_physopt_sanitize $directive] \
        [fpl26_physopt_sanitize $directive]]
}

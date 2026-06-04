from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DCP = (
    REPO_ROOT.parent
    / "fpl26-benchmarks"
    / "Input"
    / "fpl26_contest_benchmarks"
    / "corescore_500_mod_2025.1.dcp"
)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    tcl_path = output_dir / "probe_generated_clock_temp_physopt.tcl"
    jsonl_path = output_dir / "probe_records.jsonl"
    checkpoint_path = output_dir / "post_physopt_probe.dcp"
    tcl_path.write_text(
        _tcl_script(
            dcp=args.dcp.resolve(),
            clock=args.clock,
            target_setup_wns_ns=args.target_setup_wns_ns,
            physopt_directive=args.directive,
            run_physopt=not args.skip_physopt,
            checkpoint_path=checkpoint_path,
            jsonl_path=jsonl_path,
        ),
        encoding="utf-8",
    )
    command = [
        args.vivado_executable,
        "-mode",
        "batch",
        "-source",
        str(tcl_path),
        "-nojournal",
        "-log",
        str(output_dir / "vivado_probe.log"),
    ]
    result = subprocess.run(
        command,
        cwd=output_dir,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=args.timeout_sec,
    )
    (output_dir / "vivado_probe.stdout.txt").write_text(
        result.stdout,
        encoding="utf-8",
        errors="replace",
    )
    summary = _summarize(jsonl_path)
    summary.update(
        {
            "command": command,
            "returncode": result.returncode,
            "output_dir": str(output_dir),
            "tcl_path": str(tcl_path),
            "jsonl_path": str(jsonl_path),
            "stdout_path": str(output_dir / "vivado_probe.stdout.txt"),
            "log_path": str(output_dir / "vivado_probe.log"),
            "checkpoint_path": str(checkpoint_path),
        }
    )
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    if result.returncode != 0:
        return result.returncode
    return 0 if summary.get("status") == "ok" else 1


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Probe whether a temporary generated-clock recreation can be applied, "
            "used for phys_opt_design, and fully restored on a routed DCP."
        )
    )
    parser.add_argument("--dcp", type=Path, default=DEFAULT_DCP)
    parser.add_argument("--clock", default="clk_fpl26contest")
    parser.add_argument("--target-setup-wns-ns", type=float, default=-0.5)
    parser.add_argument("--directive", default=None)
    parser.add_argument("--skip-physopt", action="store_true")
    parser.add_argument("--vivado-executable", default="vivado")
    parser.add_argument("--timeout-sec", type=int, default=7200)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=(
            REPO_ROOT
            / "tools"
            / "tmp"
            / "generated_clock_probe_runs"
            / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        ),
    )
    return parser.parse_args(argv)


def _summarize(jsonl_path: Path) -> dict[str, object]:
    records: list[dict[str, object]] = []
    if jsonl_path.exists():
        for line in jsonl_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.strip():
                records.append(json.loads(line))
    by_event = {str(record.get("event")): record for record in records}
    status = "ok" if "probe_success" in by_event else "failed"
    if "probe_error" in by_event:
        status = "failed"
    return {
        "status": status,
        "record_count": len(records),
        "events": [record.get("event") for record in records],
        "clock_before": by_event.get("clock_before"),
        "clock_during": by_event.get("clock_during"),
        "clock_restored": by_event.get("clock_restored"),
        "physopt": by_event.get("physopt"),
        "error": by_event.get("probe_error"),
    }


def _tcl_script(
    *,
    dcp: Path,
    clock: str,
    target_setup_wns_ns: float,
    physopt_directive: str | None,
    run_physopt: bool,
    checkpoint_path: Path,
    jsonl_path: Path,
) -> str:
    directive_line = (
        "phys_opt_design"
        if not physopt_directive
        else f"phys_opt_design -directive {_tcl_word(physopt_directive)}"
    )
    run_physopt_tcl = (
        f"""
        set physopt_started [clock seconds]
        if {{[catch {{
            {directive_line}
        }} physopt_message]}} {{
            fpl26_probe_record physopt [dict create status failed message $physopt_message]
            error [format "phys_opt_design failed: %s" $physopt_message]
        }}
        fpl26_probe_record physopt [dict create status succeeded duration_sec [expr {{[clock seconds] - $physopt_started}}]]
        """
        if run_physopt
        else "fpl26_probe_record physopt [dict create status skipped]"
    )
    return f"""
set fpl26_probe_jsonl {_tcl_word(jsonl_path.as_posix())}
set fpl26_probe_clock_name {_tcl_word(clock)}
set fpl26_probe_target_setup_wns_ns {target_setup_wns_ns:.9f}
set fpl26_probe_checkpoint_path {_tcl_word(checkpoint_path.as_posix())}

proc fpl26_probe_json_quote {{value}} {{
    set mapped [string map [list \\\\ \\\\\\\\ \\" \\\\\\" \\n \\\\n \\r \\\\r \\t \\\\t] $value]
    return "\\"$mapped\\""
}}

proc fpl26_probe_json_value {{value}} {{
    if {{$value eq "__null__"}} {{
        return "null"
    }}
    if {{$value eq "true" || $value eq "false"}} {{
        return $value
    }}
    if {{[string is double -strict $value]}} {{
        return $value
    }}
    return [fpl26_probe_json_quote $value]
}}

proc fpl26_probe_json_list {{values}} {{
    set parts {{}}
    foreach value $values {{
        lappend parts [fpl26_probe_json_value $value]
    }}
    return "\\[[join $parts ,]\\]"
}}

proc fpl26_probe_json_dict {{dict_value}} {{
    set parts {{}}
    foreach {{key value}} $dict_value {{
        set encoded [fpl26_probe_json_value $value]
        lappend parts "[fpl26_probe_json_quote $key]:$encoded"
    }}
    return "{{[join $parts ,]}}"
}}

proc fpl26_probe_record {{event fields}} {{
    set payload [dict create event $event timestamp_utc [clock format [clock seconds] -gmt true -format "%Y-%m-%dT%H:%M:%SZ"]]
    foreach {{key value}} $fields {{
        dict set payload $key $value
    }}
    set fp [open $::fpl26_probe_jsonl a]
    puts $fp [fpl26_probe_json_dict $payload]
    close $fp
}}

proc fpl26_probe_bool {{value}} {{
    if {{$value}} {{ return true }}
    return false
}}

proc fpl26_probe_get_property {{name object}} {{
    if {{[catch {{set value [get_property $name $object]}} message]}} {{
        return "__null__"
    }}
    if {{$value eq ""}} {{
        return "__null__"
    }}
    return $value
}}

proc fpl26_probe_clock_record {{event clock}} {{
    set props [dict create \\
        name [get_property NAME $clock] \\
        period [fpl26_probe_get_property PERIOD $clock] \\
        waveform [fpl26_probe_get_property WAVEFORM $clock] \\
        is_generated [fpl26_probe_bool [get_property IS_GENERATED $clock]] \\
        is_virtual [fpl26_probe_bool [get_property IS_VIRTUAL $clock]] \\
        source [fpl26_probe_get_property SOURCE $clock] \\
        source_pins [fpl26_probe_get_property SOURCE_PINS $clock] \\
        master_clock [fpl26_probe_get_property MASTER_CLOCK $clock] \\
        edges [fpl26_probe_get_property EDGES $clock] \\
        edge_shift [fpl26_probe_get_property EDGE_SHIFT $clock] \\
        divide_by [fpl26_probe_get_property DIVIDE_BY $clock] \\
        multiply_by [fpl26_probe_get_property MULTIPLY_BY $clock] \\
        invert [fpl26_probe_get_property INVERT $clock] \\
        combinational [fpl26_probe_get_property COMBINATIONAL $clock]]
    fpl26_probe_record $event $props
}}

proc fpl26_probe_float_close {{left right}} {{
    return [expr {{abs(double($left) - double($right)) <= 0.000001}}]
}}

proc fpl26_probe_waveform_close {{left right}} {{
    if {{[llength $left] != [llength $right]}} {{
        return 0
    }}
    for {{set index 0}} {{$index < [llength $left]}} {{incr index}} {{
        if {{![fpl26_probe_float_close [lindex $left $index] [lindex $right $index]]}} {{
            return 0
        }}
    }}
    return 1
}}

proc fpl26_probe_resolve_object {{name}} {{
    set ports [get_ports -quiet $name]
    if {{[llength $ports] == 1}} {{ return [lindex $ports 0] }}
    set pins [get_pins -hierarchical -quiet $name]
    if {{[llength $pins] == 1}} {{ return [lindex $pins 0] }}
    set nets [get_nets -hierarchical -quiet $name]
    if {{[llength $nets] == 1}} {{ return [lindex $nets 0] }}
    error [format "could not resolve exactly one source object for '%s'" $name]
}}

proc fpl26_probe_generated_source {{clock}} {{
    set source [fpl26_probe_get_property SOURCE $clock]
    if {{$source ne "__null__"}} {{
        return [lindex $source 0]
    }}
    set source_pins [fpl26_probe_get_property SOURCE_PINS $clock]
    if {{$source_pins eq "__null__" || [llength $source_pins] < 1}} {{
        error "generated clock has no SOURCE or SOURCE_PINS property"
    }}
    return [lindex $source_pins 0]
}}

proc fpl26_probe_clock_target {{clock}} {{
    set source_pins [fpl26_probe_get_property SOURCE_PINS $clock]
    if {{$source_pins ne "__null__" && [llength $source_pins] >= 1}} {{
        return [lindex $source_pins 0]
    }}
    set source [fpl26_probe_get_property SOURCE $clock]
    if {{$source ne "__null__"}} {{
        return [lindex $source 0]
    }}
    error "clock has no SOURCE_PINS or SOURCE target object"
}}

proc fpl26_probe_master_clock_name {{clock}} {{
    set master [fpl26_probe_get_property MASTER_CLOCK $clock]
    if {{$master eq "__null__"}} {{
        return "__null__"
    }}
    set master_name [get_property NAME [get_clocks $master]]
    if {{$master_name eq ""}} {{
        return [lindex $master 0]
    }}
    return $master_name
}}

proc fpl26_probe_create_generated_with_edges {{clock_name source master period waveform}} {{
    set original_edges [fpl26_probe_get_property EDGES [get_clocks $clock_name]]
    set original_edge_shift [fpl26_probe_get_property EDGE_SHIFT [get_clocks $clock_name]]
    if {{$original_edges eq "__null__" || [llength $original_edges] == 0}} {{
        error "generated clock does not expose EDGES; cannot safely recreate by edge list"
    }}
    set args [list create_generated_clock -name $clock_name]
    if {{$master ne "__null__"}} {{
        lappend args -master_clock $master
    }}
    lappend args -source $source -edges $original_edges
    if {{$original_edge_shift ne "__null__" && [llength $original_edge_shift] > 0}} {{
        lappend args -edge_shift $original_edge_shift
    }}
    lappend args $source
    eval $args
    set recreated [get_clocks $clock_name]
    if {{[llength $recreated] != 1}} {{
        error "generated clock recreation did not resolve exactly one clock"
    }}
    set recreated_period [get_property PERIOD [lindex $recreated 0]]
    set scale [expr {{double($period) / double($recreated_period)}}]
    set scaled_waveform {{}}
    foreach edge [get_property WAVEFORM [lindex $recreated 0]] {{
        lappend scaled_waveform [expr {{double($edge) * $scale}}]
    }}
    # This second command is the actual temporary period recreation. If Vivado
    # does not allow -period with the exposed edge definition for a design, the
    # probe must fail rather than silently approximate the generated clock.
    set args [list create_generated_clock -name $clock_name]
    if {{$master ne "__null__"}} {{
        lappend args -master_clock $master
    }}
    lappend args -source $source -edges $original_edges
    if {{$original_edge_shift ne "__null__" && [llength $original_edge_shift] > 0}} {{
        lappend args -edge_shift $original_edge_shift
    }}
    lappend args $source
    eval $args
}}

proc fpl26_probe_create_generated_edge_shift {{clock_name source target master period waveform}} {{
    if {{$master eq "__null__"}} {{
        error "generated clock has no MASTER_CLOCK; cannot create edge-shift temporary clock"
    }}
    set master_clocks [get_clocks -quiet $master]
    if {{[llength $master_clocks] != 1}} {{
        error [format "expected one master clock '%s', got %d" $master [llength $master_clocks]]
    }}
    set master_clock [lindex $master_clocks 0]
    set master_period [get_property PERIOD $master_clock]
    set master_waveform [get_property WAVEFORM $master_clock]
    if {{[llength $master_waveform] < 2}} {{
        error "master clock waveform did not contain rise/fall edges"
    }}
    set desired_rise [lindex $waveform 0]
    set desired_fall [lindex $waveform 1]
    set desired_next_rise [expr {{double($desired_rise) + double($period)}}]
    set master_rise [lindex $master_waveform 0]
    set master_fall [lindex $master_waveform 1]
    set master_next_rise [expr {{double($master_rise) + double($master_period)}}]
    set edge_shift [list \\
        [expr {{double($desired_rise) - double($master_rise)}}] \\
        [expr {{double($desired_fall) - double($master_fall)}}] \\
        [expr {{double($desired_next_rise) - double($master_next_rise)}}]]
    set args [list create_generated_clock -name $clock_name]
    lappend args -add -master_clock $master -source $source -edges [list 1 2 3] -edge_shift $edge_shift $target
    fpl26_probe_record recreate_attempt [dict create method create_generated_clock_edges_edge_shift args $args]
    eval $args
}}

proc fpl26_probe_restore_generated_original {{clock_name source target master multiply_by divide_by edges edge_shift}} {{
    set args [list create_generated_clock -name $clock_name]
    if {{$master ne "__null__"}} {{
        lappend args -add -master_clock $master
    }}
    lappend args -source $source
    if {{$multiply_by ne "__null__"}} {{
        lappend args -multiply_by $multiply_by
    }} elseif {{$divide_by ne "__null__"}} {{
        lappend args -divide_by $divide_by
    }} elseif {{$edges ne "__null__"}} {{
        lappend args -edges $edges
        if {{$edge_shift ne "__null__"}} {{
            lappend args -edge_shift $edge_shift
        }}
    }} else {{
        error "generated clock lacks MULTIPLY_BY, DIVIDE_BY, and EDGES; cannot restore original definition"
    }}
    lappend args $target
    fpl26_probe_record recreate_attempt [dict create method create_generated_clock_original_definition args $args]
    eval $args
}}

proc fpl26_probe_recreate_clock {{clock_name source target master period waveform is_generated mode multiply_by divide_by edges edge_shift}} {{
    if {{$is_generated}} {{
        if {{$mode eq "restore"}} {{
            fpl26_probe_restore_generated_original $clock_name $source $target $master $multiply_by $divide_by $edges $edge_shift
        }} else {{
            fpl26_probe_create_generated_edge_shift $clock_name $source $target $master $period $waveform
        }}
    }} else {{
        fpl26_probe_record recreate_attempt [dict create method create_clock_period_waveform]
        create_clock -name $clock_name -period $period -waveform $waveform $target
    }}
}}

if {{[catch {{
    file delete -force $::fpl26_probe_jsonl
    open_checkpoint {_tcl_escape_braced(str(dcp))}
    set clocks [get_clocks -quiet $::fpl26_probe_clock_name]
    if {{[llength $clocks] != 1}} {{
        error [format "expected one clock '%s', got %d" $::fpl26_probe_clock_name [llength $clocks]]
    }}
    set clock [lindex $clocks 0]
    set is_generated [get_property IS_GENERATED $clock]
    set is_virtual [get_property IS_VIRTUAL $clock]
    if {{$is_virtual}} {{
        error "virtual clocks are not supported by this probe"
    }}
    set original_period [get_property PERIOD $clock]
    set original_waveform [get_property WAVEFORM $clock]
    set original_multiply_by [fpl26_probe_get_property MULTIPLY_BY $clock]
    set original_divide_by [fpl26_probe_get_property DIVIDE_BY $clock]
    set original_edges [fpl26_probe_get_property EDGES $clock]
    set original_edge_shift [fpl26_probe_get_property EDGE_SHIFT $clock]
    set source [fpl26_probe_generated_source $clock]
    set target [fpl26_probe_clock_target $clock]
    set master [fpl26_probe_master_clock_name $clock]
    set paths [get_timing_paths -quiet -max_paths 1 -nworst 1 -setup -group $::fpl26_probe_clock_name]
    if {{[llength $paths] != 1}} {{
        error "could not query one setup timing path for target clock"
    }}
    set original_wns [get_property SLACK [lindex $paths 0]]
    set temporary_period [expr {{double($original_period) + ($::fpl26_probe_target_setup_wns_ns - double($original_wns))}}]
    if {{$temporary_period <= 0.0}} {{
        error [format "computed non-positive temporary period %.6f" $temporary_period]
    }}
    set scale [expr {{$temporary_period / double($original_period)}}]
    set temporary_waveform {{}}
    foreach edge $original_waveform {{
        lappend temporary_waveform [expr {{double($edge) * $scale}}]
    }}

    fpl26_probe_clock_record clock_before $clock
    fpl26_probe_record computed [dict create \\
        original_wns $original_wns \\
        target_setup_wns_ns $::fpl26_probe_target_setup_wns_ns \\
        temporary_period $temporary_period \\
        source $source \\
        target $target \\
        master_clock $master \\
        is_generated [fpl26_probe_bool $is_generated]]

    fpl26_probe_recreate_clock $::fpl26_probe_clock_name $source $target $master $temporary_period $temporary_waveform $is_generated temporary $original_multiply_by $original_divide_by $original_edges $original_edge_shift
    set clock [lindex [get_clocks $::fpl26_probe_clock_name] 0]
    fpl26_probe_clock_record clock_during $clock
    if {{![fpl26_probe_float_close [get_property PERIOD $clock] $temporary_period]}} {{
        error "temporary clock period was not applied"
    }}
    if {{$is_generated && ![get_property IS_GENERATED $clock]}} {{
        error "temporary clock lost generated-clock status"
    }}

    {run_physopt_tcl}

    fpl26_probe_recreate_clock $::fpl26_probe_clock_name $source $target $master $original_period $original_waveform $is_generated restore $original_multiply_by $original_divide_by $original_edges $original_edge_shift
    set restored [lindex [get_clocks $::fpl26_probe_clock_name] 0]
    fpl26_probe_clock_record clock_restored $restored
    if {{![fpl26_probe_float_close [get_property PERIOD $restored] $original_period]}} {{
        error "restored clock period does not match original"
    }}
    if {{![fpl26_probe_waveform_close [get_property WAVEFORM $restored] $original_waveform]}} {{
        error "restored clock waveform does not match original"
    }}
    if {{$is_generated && ![get_property IS_GENERATED $restored]}} {{
        error "restored clock lost generated-clock status"
    }}
    report_timing_summary -delay_type max -max_paths 10 -file [file join [file dirname $::fpl26_probe_jsonl] timing_after_restore.rpt]
    write_checkpoint -force $::fpl26_probe_checkpoint_path
    fpl26_probe_record probe_success [dict create status ok]
}} message options]}} {{
    fpl26_probe_record probe_error [dict create status failed message $message error_info [dict get $options -errorinfo]]
    puts stderr $message
    exit 1
}}
exit 0
""".strip()


def _tcl_word(value: str) -> str:
    if "{" in value or "}" in value or "\n" in value or "\r" in value:
        raise ValueError(f"cannot brace-quote Tcl word: {value!r}")
    return "{" + value + "}"


def _tcl_escape_braced(value: str) -> str:
    if "{" in value or "}" in value:
        raise ValueError(f"cannot safely brace Tcl value: {value!r}")
    return value.replace("\\", "/")


if __name__ == "__main__":
    raise SystemExit(main())

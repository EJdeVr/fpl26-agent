from __future__ import annotations

import sys


for raw_line in sys.stdin:
    line = raw_line.strip()
    if line == "exit":
        break
    if line.startswith("open_checkpoint ") or "catch {open_checkpoint " in line:
        print(
            "FPL26_CHECKPOINT schema_version=1 status=ok "
            "operation=open_checkpoint path={fixture.dcp}",
            flush=True,
        )
    elif line.startswith("write_checkpoint ") or "catch {write_checkpoint -force " in line:
        print(
            "FPL26_CHECKPOINT schema_version=1 status=ok "
            "operation=write_checkpoint path={fixture.dcp}",
            flush=True,
        )
    elif "fpl26_query_contest_clock_and_critical_paths" in line:
        print(
            "FPL26_CONTEST_CLOCK schema_version=1 clock_name=clk_fpl26contest "
            "period_ns=4.000000 wns_ns=-0.250000 fmax_mhz=235.294118 "
            "path_group=clk_fpl26contest",
            flush=True,
        )
        print(
            "FPL26_CONTEST_PATH schema_version=1 index=1 slack_ns=-0.250000 "
            "requirement_ns=4.000000 datapath_delay_ns=4.250000 "
            "net_delay_ns=2.000000 logic_delay_ns=2.250000 logic_levels=3 "
            "group=clk_fpl26contest startpoint_pin=a/C endpoint_pin=b/D "
            "pins=a/Q|b/D cells=a|b nets=a_to_b "
            "net_source_pins=a/Q net_sink_pins=b/D",
            flush=True,
        )
    elif "fpl26_query_contest_clock" in line:
        print(
            "FPL26_CONTEST_CLOCK schema_version=1 clock_name=clk_fpl26contest "
            "period_ns=4.000000 wns_ns=-0.250000 fmax_mhz=235.294118 "
            "path_group=clk_fpl26contest",
            flush=True,
        )
    elif "fpl26_fast_gate" in line:
        print(
            "FPL26_FAST_GATE schema_version=1 route_ok=1 hold_ok=1 "
            "pulse_width_ok=1 hold_wns_ns=0.010 pulse_width_violations=0",
            flush=True,
        )
    elif line.startswith("puts "):
        text = line.removeprefix("puts ").strip("{}\"")
        if text.startswith("FPL26_CHECKPOINT"):
            continue
        print(text, flush=True)

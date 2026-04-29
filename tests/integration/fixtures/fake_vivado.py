from __future__ import annotations

import sys


for raw_line in sys.stdin:
    line = raw_line.strip()
    if line == "exit":
        break
    if line.startswith("open_checkpoint "):
        pass
    elif line.startswith("save_checkpoint "):
        pass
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
        print(line.removeprefix("puts ").strip("{}\""), flush=True)

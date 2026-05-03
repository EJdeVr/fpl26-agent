# Contest Clock Timing

## Purpose
Measure timing only on the configured contest clock domain and derive a machine-usable scoring metric.

## Core rule
Do not optimize generic whole-design WNS. The primary objective is the configured contest clock, typically `clk_fpl26contest`.

## Verified commands and properties
- `get_clocks`
- `get_property PERIOD [get_clocks <clk>]`
- `get_timing_paths`
- `report_timing_summary`
- `report_timing`
- Timing-path properties from UG912:
  - `SLACK`
  - `DATAPATH_DELAY`
  - `REQUIREMENT`
  - `GROUP`
  - `STARTPOINT_PIN`
  - `ENDPOINT_PIN`
  - `LOGIC_LEVELS`

## Project use
- Resolve the contest clock by configured name first, not by guessing the worst overall clock.
- Use the contest clock period from `PERIOD`.
- Use setup timing paths scoped to the contest clock for ranking and signoff.
- Compute contest-clock Fmax from contest period and contest slack, not from some unrelated path group.

## Practical metric pattern
- `period_ns = get_property PERIOD [get_clocks clk_fpl26contest]`
- `worst_path = lindex [get_timing_paths -setup -nworst 1 -max_paths 1 -from [get_clocks clk_fpl26contest] -to [get_clocks clk_fpl26contest]] 0`
- `slack_ns = get_property SLACK $worst_path`
- Derived Fmax in MHz:
  - `fmax_mhz = 1000.0 / (period_ns - slack_ns)`

## Domain-scoping guidance
- Same-domain setup paths: `-from [get_clocks contest] -to [get_clocks contest]`
- If the scoring clock is generated or renamed, always resolve via project configuration before query time.
- `GROUP` on a timing path is useful for confirming that a returned path belongs to the intended path group.

## What to extract
- Clock name
- Clock period
- Worst slack for the contest domain
- Required time and datapath delay for top paths
- Startpoint and endpoint pins
- Logic depth via `LOGIC_LEVELS`

## Caveats
- Exact `get_timing_paths` option spellings are version-sensitive; the command family is verified, but keep installed UG835 handy when scripting filters beyond the common `-nworst` and `-max_paths` patterns.
- Clock-domain scoping must be explicit; otherwise Vivado may return unrelated worst paths.
- Contest-clock Fmax is a derived metric for ranking. Final authority is still Vivado timing signoff on the original contest constraint.
- The contest-source scoring relation uses `PERIOD - WNS` for all WNS signs, including positive slack.

## Sources
- AMD UG835, `get_clocks`, `get_timing_paths`, `report_timing`, `report_timing_summary`
- AMD UG912, timing-path object properties
- AMD UG906, timing analysis and path interpretation
- Contest strategy/source material in `docs/sources/1_Contest_description_and_strategy_exploration.pdf`
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/get_clocks
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing_summary
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing

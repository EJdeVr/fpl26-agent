# Hold and Pulse Width

## Purpose
Keep setup-driven experiments from silently introducing hold or pulse-width failures.

## Verified commands
- `report_timing_summary`
- `report_timing`
- `report_pulse_width`

## Project use
- Every candidate that might be promoted must be hold-clean and pulse-width-clean.
- After any route repair, post-route `phys_opt_design`, or clock-related change, recheck both hold and pulse width.

## Practical patterns
- Hold summary:
  - `report_timing_summary -hold`
- Detailed min-delay inspection:
  - `report_timing -delay_type min`
- Pulse-width report:
  - `report_pulse_width`

## Machine-readable guidance
- Hold:
  - Preferred long-term pattern is Tcl object queries on min-delay timing paths, but the exact `get_timing_paths` min-delay filter combination was not fully re-verified here.
  - Short-term reliable fallback is parsing `report_timing_summary -hold` for worst hold slack on the relevant domains.
- Pulse width:
  - `report_pulse_width` is the main report to gate on.
  - Treat its text formatting as version-sensitive and wrap parsing with conservative checks.

## Caveats
- Setup improvements from placement or routing changes can reduce hold margin.
- Clock-network changes can improve setup while harming hold and pulse width in distant parts of the design.
- Pulse-width failures are easy to miss if only setup and hold summaries are checked.

## Recommended promotion rule
- Reject a candidate if any of the following are true:
  - negative hold slack
  - pulse-width violations
  - route-status failure
  - DRC failure

## Sources
- AMD UG835, `report_timing_summary`, `report_timing`, `report_pulse_width`
- AMD UG906, setup/hold/pulse-width analysis guidance
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_pulse_width
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing_summary

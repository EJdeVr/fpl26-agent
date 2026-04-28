# Congestion and QoR

## Purpose
Collect diagnostics that explain whether a bad contest-clock path is placement-dominated, routing-dominated, or likely fixable by a specific implementation pass.

## Verified commands
- `report_design_analysis`
- `report_qor_suggestions`
- `report_qor_assessment`
- `report_route_status`

## Project use
- Use congestion and complexity reports to decide whether to try:
  - routing repair
  - local placement repair
  - post-route `phys_opt_design`
  - temporary pblock bounding
- Use QoR suggestions as hints, not as blind directives.

## Useful report families
- `report_design_analysis` for congestion, timing-path characteristics, and routed-placement diagnostics
- `report_qor_suggestions` for tool-generated improvement hints
- `report_qor_assessment` for broader QoR health
- `report_route_status` to correlate route health with congestion data

## Machine-readable guidance
- If a report supports structured output in your installed Vivado version, prefer that.
- Otherwise, treat these reports as advisory text inputs for human review or lightweight heuristic parsing.
- For automation, keep extracted fields narrow:
  - congestion hotspots
  - route-status error counts
  - suggestion categories
  - path families or modules repeatedly implicated

## Caveats
- QoR suggestions can be broad and are not inherently local-ECO-safe.
- Congestion reports can point to symptoms rather than the root cause.
- Final promotion decisions should still be based on contest-clock timing plus legality, hold, and pulse-width gates.

## Sources
- AMD UG835, `report_design_analysis`, `report_qor_suggestions`, `report_qor_assessment`, `report_route_status`
- AMD UG906, congestion, timing closure, and QoR-analysis workflows
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_design_analysis

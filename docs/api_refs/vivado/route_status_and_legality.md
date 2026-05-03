# Route Status and Legality

## Purpose
Quickly reject candidates that are no longer fully routed, have routing errors, or introduce obvious DRC damage.

## Verified commands
- `report_route_status`
- `report_drc`
- `get_drc_violations`

## High-value options and patterns
- `report_route_status -boolean_check <check_name>`, for example
  `PLACED_FULLY`, `ROUTED_FULLY`, `PARTIALLY_ROUTED`, or `ERRORS_IN_ROUTES`
- `report_route_status -of_objects [get_nets ...]` for narrowed inspection
- `report_drc` with focused check sets when runtime matters
- `get_drc_violations` for object-based follow-up after a DRC run

## Project use
- Run a cheap legality gate after every repaired candidate before deeper timing signoff.
- Use explicit `report_route_status -boolean_check <check_name>` calls for
  machine-friendly pass/fail style output.
- Use `report_drc` to catch obvious implementation damage before spending time on full timing analysis.

## What to parse
- `report_route_status -boolean_check <check_name>` is the best first parser target for:
  - fully routed
  - route errors present or absent
  - logical indicators that the design is safe to send into timing signoff
- `get_drc_violations` count is useful for a second machine gate.

## Recommended gate order
1. `report_route_status -boolean_check ROUTED_FULLY` plus companion checks for placement, partial routing, and route errors
2. `report_drc` or targeted DRC checks
3. `llength [get_drc_violations]`

## Caveats
- Route-status success does not prove hold or pulse-width cleanliness.
- DRC scope and runtime vary a lot by check family; for candidate triage, use a focused set and reserve the broader sweep for promotion.
- Local net filtering with `-of_objects` is useful, but final promotion should still use whole-design checks.

## Sources
- AMD UG835, `report_route_status`, `report_drc`, `get_drc_violations`
- AMD UG904, implementation legality and routing repair context
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_route_status
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_drc

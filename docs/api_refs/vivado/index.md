# Vivado Index

## Topical pages
- [`session_and_checkpointing.md`](./session_and_checkpointing.md): open/reload/write DCPs, preserve constraints, rollback-safe Tcl loops.
- [`contest_clock_timing.md`](./contest_clock_timing.md): contest-clock period, WNS, Fmax, clock-domain scoping.
- [`timing_reports.md`](./timing_reports.md): timing path objects, machine-readable export, net-vs-logic extraction caveats.
- [`route_status_and_legality.md`](./route_status_and_legality.md): fully-routed checks, route errors, DRC gates.
- [`hold_and_pulse_width.md`](./hold_and_pulse_width.md): hold and pulse-width validation patterns.
- [`incremental_routing.md`](./incremental_routing.md): local reroute, preserved routing, incremental reuse.
- [`physopt.md`](./physopt.md): post-route `phys_opt_design` passes and directives.
- [`eco_placement_and_legalization.md`](./eco_placement_and_legalization.md): direct ECO edits, `place_cell`, legalization, locks.
- [`pblocks_and_constraints.md`](./pblocks_and_constraints.md): temporary pblocks and bounded repair regions.
- [`clock_constraints_and_clock_opt.md`](./clock_constraints_and_clock_opt.md): tighten/restore contest clock, clock-network risk checks.
- [`congestion_and_qor.md`](./congestion_and_qor.md): congestion, complexity, QoR suggestions, routing-dominated paths.
- [`dcp_promotion_signoff.md`](./dcp_promotion_signoff.md): promotion-grade validation and rejection logging.
- [`examples.md`](./examples.md): official examples and extra features worth mining later.

## High-value commands
- `open_checkpoint`
- `write_checkpoint`
- `get_clocks`
- `get_timing_paths`
- `report_timing`
- `report_timing_summary`
- `report_route_status`
- `report_drc`
- `report_pulse_width`
- `route_design`
- `phys_opt_design`
- `place_cell`
- `create_pblock`
- `report_design_analysis`
- `report_qor_suggestions`

## Best first searches
- `rg "open_checkpoint|write_checkpoint|close_design" docs/api_refs/vivado`
- `rg "clk_fpl26contest|get_clocks|PERIOD|SLACK" docs/api_refs/vivado`
- `rg "report_route_status|report_drc|report_pulse_width" docs/api_refs/vivado`
- `rg "route_design|phys_opt_design|report_incremental_reuse" docs/api_refs/vivado`

# Vivado Reference

Practical Vivado Tcl notes for post-route optimization work on UltraScale+ `xcvu3p`.

## Recommended entry points
- [`index.md`](./index.md): page map and command families.
- [`capability_inventory.md`](./capability_inventory.md): capability-to-command map for the optimizer flow.
- [`session_and_checkpointing.md`](./session_and_checkpointing.md): start here for persistent DCP workflows and rollback.
- [`dcp_promotion_signoff.md`](./dcp_promotion_signoff.md): promotion gate and candidate rejection logic.
- [`method_cards/README.md`](./method_cards/README.md): focused command and operation recipes.
- [`../CONTRACTS.md`](../CONTRACTS.md): shared type, output, side-effect, and verification conventions used by method cards.

## Coverage
- Persistent checkpoint loops.
- Contest-clock timing measurement.
- Route legality, DRC, hold, and pulse-width checks.
- Incremental repair after local ECO damage.
- Post-route `phys_opt_design` usage.
- Temporary pblocks and constrained local repair.
- Clock tightening, clock-network inspection, and promotion signoff.

## Intentional omissions
- Full project-mode tutorials.
- Broad synthesis coverage.
- Exhaustive command-option listings copied from UG835.

## Search handles
- Commands: `open_checkpoint`, `write_checkpoint`, `get_timing_paths`, `report_timing_summary`, `report_route_status`, `route_design`, `phys_opt_design`
- Reports: `report_pulse_width`, `report_drc`, `report_design_analysis`, `report_qor_suggestions`, `report_incremental_reuse`
- Properties: `PERIOD`, `SLACK`, `DATAPATH_DELAY`, `GROUP`, `IS_LOC_FIXED`, `IS_BEL_FIXED`

## Primary sources used
- AMD Vivado Design Suite Tcl Command Reference Guide UG835
- AMD Vivado Design Suite User Guide: Using Tcl Scripting UG894
- AMD Vivado Design Suite User Guide: Implementation UG904
- AMD Vivado Design Suite User Guide: Design Analysis and Closure Techniques UG906
- AMD Vivado Design Suite User Guide: Using Constraints UG903
- AMD Vivado Design Suite Properties Reference Guide UG912

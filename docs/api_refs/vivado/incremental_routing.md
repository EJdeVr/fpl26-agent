# Incremental Routing

## Purpose
Repair local routing damage after ECO edits while preserving as much of the original routed design as possible.

## Verified command family
- `route_design`
- `read_checkpoint -incremental`
- `report_incremental_reuse`

## Project use
- Accept a scratch DCP from RapidWright that may have some local unrouted nets.
- Let Vivado reroute only damaged or explicitly selected nets where possible.
- Use incremental checkpoints to keep most of the original implementation intact.

## Verified or commonly used options
- `route_design -nets [get_nets ...]`
- `route_design -preserve`
- `read_checkpoint -incremental`
- `report_incremental_reuse`

## Workflow patterns
- Local reroute after small ECO:
  1. open scratch DCP
  2. run `route_design -nets [get_nets ...]` when the changed net set is known
  3. follow with legality and timing gates
- Incremental reuse flow:
  1. load design
  2. `read_checkpoint -incremental <reference.dcp>`
  3. rerun implementation step(s) as needed
  4. inspect `report_incremental_reuse`

## Caveats
- Exact effectiveness depends on how much routing was damaged by the ECO.
- `route_design -preserve` is useful conceptually for protecting existing routing, but verify the exact option behavior against your installed UG835/UG904 before depending on it in automation.
- A locally rerouted design still needs hold and pulse-width revalidation.
- If too many nets are perturbed, starting from a clean known-good DCP may be safer than trying to salvage the current candidate.

## Sources
- AMD UG835, `route_design`, `read_checkpoint`, `report_incremental_reuse`
- AMD UG904, incremental implementation and routing-repair guidance
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/route_design
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/read_checkpoint

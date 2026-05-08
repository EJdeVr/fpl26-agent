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
- `route_design -unroute -nets [get_nets ...]`
- `route_design -unroute -pins [get_pins ...]`
- `route_design -pins [get_pins ...] -auto_delay`
- `route_design -nets [get_nets ...] -auto_delay`
- `route_design -nets [get_nets ...] -delay`
- `route_design -preserve`
- `read_checkpoint -incremental`
- `report_incremental_reuse`

## Workflow patterns
- Local reroute after small ECO:
  1. open scratch DCP
  2. resolve selected net/pin names by Tcl-glob-escaped candidate lookup plus exact `get_property NAME` comparison to the persisted requested name
  3. for the active P5 hybrid selective-reroute path, let RapidWright validate the bounded candidate branch pool against the actual routed DCP, choose the final physically reroutable branch subset, perform local branch/subtree damage, and emit the exact net repair scope
  4. for the normal `repair_mode:auto` path, run `route_design -nets <one exact net> -delay` one net at a time and immediately prove the design is route-clean with `report_route_status -boolean_check`
  5. keep explicit `targeted_nets_auto_delay` as an opt-in bounded net-set mode when the caller deliberately wants constraint-driven repair
  6. follow with legality and timing gates
- Incremental reuse flow:
  1. load design
  2. `read_checkpoint -incremental <reference.dcp>`
  3. rerun implementation step(s) as needed
  4. inspect `report_incremental_reuse`

## Caveats
- Exact effectiveness depends on how much routing was damaged by the ECO.
- `route_design -preserve` is useful conceptually for protecting existing routing, but it is not exposed by the active P5 optimizer because there is no controller-level partial-route recovery path.
- UG835 describes `-delay` as timing-driven routing for nets, and recommends routing one net at a time to avoid competition for the same routing resources.
- UG835 describes `-auto_delay` as a constraint-driven route mode for selected nets or pins and recommends keeping the selected count bounded; P5 keeps it explicit because violated setup constraints and tight hold margins can make it worse than shortest-delay local repair.
- P5 rejects or skips broad control-like physical sink bundles before RW unroute because a logical timing branch can map to several physical site pins on a shared valid/ready/reset-style net. Python rankings are planner hints; RapidWright owns final candidate validation and reports `candidate_scope` rejection counts.
- `route_design -unroute` should be paired with an explicitly resolved selected net or pin collection. Do not use it as a broad route reset in the optimizer control path.
- Bare `get_nets <name>` and `get_pins <name>` are pattern-style Vivado lookups, so P5 selective reroute escapes Tcl glob metacharacters before candidate lookup and accepts an object only when `get_property NAME` exactly matches the supplied name.
- P5 treats Python critical-path evidence as a planner hint and RapidWright as the local physical damage authority. The Vivado repair helper repairs exact resolved net names only and rejects a repaired candidate immediately if whole-design route status is not clean.
- P5 rejects clock, static, fixed-route, unresolved, ambiguous, site-local-only, broad-control, duplicate, and weak-hold-margin reroute scopes before mutation or skips them during RW candidate-pool validation.
- A locally rerouted design still needs hold and pulse-width revalidation.
- If too many nets are perturbed, starting from a clean known-good DCP may be safer than trying to salvage the current candidate.

## Sources
- AMD UG835, `route_design`, `read_checkpoint`, `report_incremental_reuse`
- AMD UG904, incremental implementation and routing-repair guidance
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/route_design
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/read_checkpoint

# Selective route repair

## Purpose
Repair only damaged or selected nets after a local ECO.

## Project use
This is the main Vivado-side recovery step after RapidWright creates a scratch DCP with a small amount of routing damage.

## Relevant Vivado Tcl commands / options / properties
- `route_design -nets [get_nets ...]`
- `route_design -unroute -nets [get_nets ...]`
- `route_design -unroute -pins [get_pins ...]`
- `route_design -pins [get_pins ...] -auto_delay`
- `route_design -nets [get_nets ...] -delay`
- `route_design -preserve`
- `read_checkpoint -incremental`
- `report_incremental_reuse`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `changed_net_names` | `list<string>` | yes when `net_delay_individual` | project-derived | Names should come from structured branch evidence and be rechecked in Vivado as single-sink before whole-net repair. |
| `changed_pin_names` | `list<string>` | yes when `pin_auto_delay` | project-derived | Use sink pins selected from Vivado critical-path branch evidence for multi-sink branch repair. |
| `changed_nets` | `object_collection` | yes | verified | Resolved by `get_nets` candidate lookup plus exact `NAME` property filtering before routing. |
| `changed_pins` | `object_collection` | no | partial | Resolved by `get_pins` candidate lookup plus exact `NAME` property filtering before targeted pin unroute/reroute. |
| `reference_dcp` | `path` | no | verified | Used with incremental checkpoint flow when applicable. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `routed_design` | Vivado design state | partial | state | Must pass route legality gate before promotion. |
| `incremental_reuse_report` | `report_text` or `file` | verified | report | Diagnostic only. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `route_design` | `-nets <object_collection>` | mutated route state | verified | `mutates_routing` |
| `route_design` | `-unroute -nets <object_collection>` | mutated route state | partial | `mutates_routing` |
| `route_design` | `-unroute -pins <object_collection>` | mutated route state | partial | `mutates_routing` |
| `route_design` | `-pins <object_collection> -auto_delay` | mutated route state | partial | `mutates_routing` |
| `route_design` | `-nets <single-net object_collection> -delay` | mutated route state | partial | `mutates_routing` |
| `route_design` | `-preserve -directive RuntimeOptimized` | mutated route state | partial | `mutates_routing` |
| `read_checkpoint` | `-incremental <path>` | incremental reference state | verified | `invalidates_handles`/stateful |
| `report_incremental_reuse` | none/options | `report_text` or `file` | verified | `read_only`/`writes_files` |

## Input state
- Open DCP with known changed or unrouted nets
- Optional reference checkpoint for incremental reuse

## Output
- More complete routed design
- Optional incremental reuse diagnostics

## Machine-readable parsing notes
- Persist exact selected net and pin names, source path indexes, branch indexes, source/sink pins, path slack/delay fields, route mode, route options, and route signatures.
- Treat bare `get_nets <name>` and `get_pins <name>` as pattern-style candidate lookups only; the automation must escape glob metacharacters and require exactly one object whose `get_property NAME` equals the persisted requested string before mutation.
- Critical-path evidence can understate real fanout. Before `net_delay_individual`, count Vivado input sink pins for each exact net and reject anything other than exactly one sink.
- Capture `report_incremental_reuse` output when a reference checkpoint is involved.
- A repeated net name alone is not enough evidence for `shared_subpath`; prefer repeated selected sink pins or other physical route/corridor signatures.
- If repeated net evidence looks like a high-fanout separable sink cluster, record a later P6 replication candidate and skip P5 mutation.

## Failure modes
- One or more changed net names resolve to an empty collection.
- A supplied net or pin name has no exact `NAME` match among lookup candidates, or multiple exact matches, so the repair must fail closed before unroute/reroute.
- The selected scope is a clock net, static net, fixed-route net, multi-sink whole-net `-delay` scope, site-local-only branch, or a branch selected while hold margin is not strong enough.
- Local reroute disturbs unrelated routing despite preservation intent.
- Route repair succeeds but creates hold, pulse-width, or DRC failures.

## Caveats
- The exact behavior of `-preserve` and other route directives should be rechecked against the installed UG835/UG904 before full automation.
- Large damaged regions may be cheaper to discard and reload from a cleaner checkpoint.

## Example Tcl pattern
```tcl
set requested_name {net_a}
set candidate_nets [get_nets $requested_name]
set changed_nets [list]
foreach net $candidate_nets {
    if {[get_property NAME $net] eq $requested_name} {
        lappend changed_nets $net
    }
}
route_design -unroute -nets $changed_nets
route_design -nets $changed_nets
```

P5 hardened branch-pin pattern:
```tcl
set one_pin [list $sink_pin]
route_design -unroute -pins $one_pin
route_design -pins $one_pin -auto_delay
```

P5 hardened individual net pattern:
```tcl
set one_net [list $net]
if {[llength [get_pins -quiet -of_objects $net -filter {DIRECTION == IN}]] != 1} {
    error "whole-net delay reroute requires exactly one sink"
}
route_design -unroute -nets $one_net
route_design -nets $one_net -delay
```

## Sources
- AMD UG835: `route_design`, `read_checkpoint`, `report_incremental_reuse`
- AMD UG904: incremental implementation guidance

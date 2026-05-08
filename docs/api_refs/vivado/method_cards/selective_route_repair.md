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
- `route_design -nets [get_nets ...] -auto_delay`
- `route_design -nets [get_nets ...] -delay`
- `route_design -preserve`
- `read_checkpoint -incremental`
- `report_incremental_reuse`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `changed_net_names` | `list<string>` | yes for active P5 repair | project-derived | Names come from RW `repair_scope.net_names` after Python supplied a bounded candidate pool, RW selected the final physically reroutable branch subset, and RW performed local damage. |
| `changed_pin_names` | `list<string>` | no for active P5 repair | project-derived | Historical pin repair is not used for hybrid `branch_subtree` damage because one logical Vivado pin can map to multiple physical site pins. |
| `changed_nets` | `object_collection` | yes | verified | Resolved by `get_nets` candidate lookup plus exact `NAME` property filtering before routing. |
| `changed_pins` | `object_collection` | no | partial | Resolved helper support is retained for exact-name validation patterns, but the active P5 helper rejects pin repair scope. |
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
| `route_design` | `-nets <bounded object_collection> -auto_delay` | mutated route state | partial | `mutates_routing` |
| `route_design` | `-nets <single-net object_collection> -delay` | mutated route state | partial | `mutates_routing` |
| `report_route_status` | `-boolean_check <check_name>` | boolean | verified | `read_only`; used immediately after repair |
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
- For `repair_mode:auto`, map the RW net repair scope to `targeted_nets_delay`: run `route_design -nets <one resolved net> -delay` one net at a time, then immediately require whole-design route-clean status.
- Keep `targeted_nets_auto_delay` as an explicit opt-in bounded net-set mode; it is constraint-driven and can be worse on already-violating designs.
- Treat Python critical-path evidence as ranking input. RapidWright owns final candidate validation and should report `selected_branch_evidence` plus `candidate_scope` rejection counts before Vivado repair.
- Capture `report_incremental_reuse` output when a reference checkpoint is involved.
- A repeated net name alone is not enough evidence for `shared_subpath`; prefer repeated selected sink pins or other physical route/corridor signatures.
- If repeated net evidence looks like a high-fanout separable sink cluster, record a later P6 replication candidate and skip P5 mutation.

## Failure modes
- One or more changed net names resolve to an empty collection.
- A supplied net or pin name has no exact `NAME` match among lookup candidates, or multiple exact matches, so the repair must fail closed before unroute/reroute.
- The selected scope is a clock net, static net, fixed-route net, broad control-like physical sink bundle, multi-sink whole-net `-delay` scope, site-local-only branch, duplicate physical route signature, no-PIP branch, or a branch selected while hold margin is not strong enough.
- Local reroute disturbs unrelated routing despite preservation intent.
- `route_design` returns command success but leaves partial or erroneous routing; active P5 helper must emit `route_not_clean` before saving/evaluating the candidate.
- Route repair succeeds and is route-clean but creates hold, pulse-width, timing, or DRC failures.

## Caveats
- `route_design -preserve` and route directives are not part of the active P5 wrapper; add them only with a controller-owned partial-route recovery path and fresh real-tool verification.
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
error "inactive for hybrid branch_subtree damage"
```

P5 explicit bounded net-auto pattern:
```tcl
set changed_nets [list $net_a $net_b]
route_design -nets $changed_nets -auto_delay
foreach check {PLACED_FULLY ROUTED_FULLY PARTIALLY_ROUTED ERRORS_IN_ROUTES} {
    set route_value($check) [report_route_status -boolean_check $check]
}
```

P5 hardened individual net pattern:
```tcl
set one_net [list $net]
route_design -nets $one_net -delay
```

## Sources
- AMD UG835: `route_design`, `read_checkpoint`, `report_incremental_reuse`
- AMD UG904: incremental implementation guidance

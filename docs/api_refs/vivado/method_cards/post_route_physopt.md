# Post-route phys_opt_design

## Purpose
Apply built-in physical optimization to a routed design as a cheap improvement pass.

## Project use
Useful after local reroute or as a low-effort candidate improver before final signoff.

## Relevant Vivado Tcl commands / options / properties
- `phys_opt_design`
- `phys_opt_design -directive <directive>`
- `phys_opt_design -fanout_opt`
- `phys_opt_design -critical_cell_opt`
- `phys_opt_design -placement_opt`
- `phys_opt_design -routing_opt`
- `phys_opt_design -path_groups <path_group>`
- `phys_opt_design -rewire`
- `phys_opt_design -hold_fix`
- `phys_opt_design -aggressive_hold_fix`
- `phys_opt_design -critical_pin_opt`
- `phys_opt_design -force_replication_on_nets`
- `phys_opt_design -retime`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `open_design` | Vivado routed design state | yes | verified | Intended for post-route candidate improvement. |
| `option_set` | `list<string>` | yes | partial | Use only options verified for the installed Vivado version. |
| `path_group` | `string/object` | yes for P5 scoped presets | verified | Exact contest path group used with `-path_groups`. |
| `force_replication_nets` | `object_collection` | no | partial | For `-force_replication_on_nets`; requires careful scope logging. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `optimized_design` | Vivado design state | verified | state | Mutated in memory. |
| `option_log` | `list<string>` | project-derived | stable | Persist exact options used for candidate provenance. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `phys_opt_design` | none | mutated implementation | verified | `mutates_placement`, `mutates_routing` |
| `phys_opt_design` | `-directive <string>` | mutated implementation | verified | `mutates_placement`, `mutates_routing` |
| `phys_opt_design` | `-hold_fix`, `-rewire`, `-routing_opt`, etc. | mutated implementation | verified | `mutates_placement`, `mutates_routing`, possible `mutates_netlist` |
| `phys_opt_design` | `-routing_opt -path_groups <contest_group>` | mutated implementation | verified | `mutates_routing` |
| `phys_opt_design` | `-placement_opt -routing_opt -path_groups <contest_group>` | mutated implementation | verified | `mutates_placement`, `mutates_routing` |
| `phys_opt_design` | `-force_replication_on_nets <nets>` | mutated implementation | verified | `mutates_netlist`, `mutates_placement`, `mutates_routing` |

## Input state
- Open routed design
- Contest clock and constraints present

## Output
- Mutated implementation in memory

## Machine-readable parsing notes
- Log the exact option set used per candidate.
- Resolve the contest path group exactly before issuing scoped P5 presets.
- Recompute route-status, hold, pulse-width, and contest-clock timing after every run.

## Failure modes
- Optimization improves setup but fails hold or pulse-width gates.
- Replication or retiming changes too much state for local attribution.
- Option spelling or directive availability differs in installed Vivado.

## Caveats
- `-retime`, replication, and clock-sensitive options can increase change scope and risk.
- `RuntimeOptimized`/`Explore` directive fallbacks are broader than the explicit P5 scoped option sets; UG835 documents fanout replication behavior in these directive families, so they should remain legacy/fallback only and must still pass exact logical-hash equivalence.
- Post-route setup wins must never bypass hold and pulse-width revalidation.

## Example Tcl pattern
```tcl
phys_opt_design -routing_opt -path_groups $contest_group
phys_opt_design -placement_opt -routing_opt -path_groups $contest_group
```

## Sources
- AMD UG835: `phys_opt_design`
- AMD UG904: physical optimization phases and options

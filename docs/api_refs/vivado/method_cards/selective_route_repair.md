# Selective route repair

## Purpose
Repair only damaged or selected nets after a local ECO.

## Project use
This is the main Vivado-side recovery step after RapidWright creates a scratch DCP with a small amount of routing damage.

## Relevant Vivado Tcl commands / options / properties
- `route_design -nets [get_nets ...]`
- `route_design -unroute -nets [get_nets ...]`
- `route_design -unroute -pins [get_pins ...]`
- `route_design -preserve`
- `read_checkpoint -incremental`
- `report_incremental_reuse`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `changed_net_names` | `list<string>` | yes | project-derived | Names should come from RapidWright metadata or Vivado diff logging. |
| `changed_pin_names` | `list<string>` | no | project-derived | Use only for a bounded pin scope selected from structured path evidence. |
| `changed_nets` | `object_collection` | yes | verified | Resolved with `get_nets` before routing. |
| `changed_pins` | `object_collection` | no | partial | Resolved with `get_pins` before targeted pin unroute/reroute. |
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
| `route_design` | `-pins <object_collection>` | mutated route state | partial | `mutates_routing` |
| `route_design` | `-preserve` | mutated route state | partial | `mutates_routing` |
| `read_checkpoint` | `-incremental <path>` | incremental reference state | verified | `invalidates_handles`/stateful |
| `report_incremental_reuse` | none/options | `report_text` or `file` | verified | `read_only`/`writes_files` |

## Input state
- Open DCP with known changed or unrouted nets
- Optional reference checkpoint for incremental reuse

## Output
- More complete routed design
- Optional incremental reuse diagnostics

## Machine-readable parsing notes
- Persist the exact net list used for `route_design -nets`.
- Capture `report_incremental_reuse` output when a reference checkpoint is involved.

## Failure modes
- One or more changed net names resolve to an empty collection.
- Local reroute disturbs unrelated routing despite preservation intent.
- Route repair succeeds but creates hold, pulse-width, or DRC failures.

## Caveats
- The exact behavior of `-preserve` and other route directives should be rechecked against the installed UG835/UG904 before full automation.
- Large damaged regions may be cheaper to discard and reload from a cleaner checkpoint.

## Example Tcl pattern
```tcl
set changed_nets [get_nets {net_a net_b}]
route_design -unroute -nets $changed_nets
route_design -nets $changed_nets
```

## Sources
- AMD UG835: `route_design`, `read_checkpoint`, `report_incremental_reuse`
- AMD UG904: incremental implementation guidance

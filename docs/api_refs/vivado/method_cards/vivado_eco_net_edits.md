# Vivado ECO net edits

## Purpose
Make very small direct netlist edits inside Vivado when that is simpler than round-tripping through RapidWright.

## Project use
Useful for tiny reconnect experiments, local helper insertion, or constraint-driven validation of a minimal structural change.

## Relevant Vivado Tcl commands / options / properties
- `create_cell`
- `create_net`
- `connect_net`
- `disconnect_net`
- `remove_cell`
- `remove_net`
- `place_cell`
- `route_design -nets`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `edit_plan` | `list<object>` | yes | project-derived | Explicit cells, nets, pins, and intended connections. |
| `cell_name` | `string` | as needed | verified | For create/remove/place operations. |
| `net_name` | `string` | as needed | verified | For create/remove/connect/disconnect operations. |
| `pin_objects` | `object_collection` | as needed | verified | Resolve with `get_pins` before connect/disconnect. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `modified_connectivity` | Vivado design state | verified | state | Must be route-repaired and signoff-checked. |
| `changed_nets` | `list<string>` | project-derived | stable | Feed to `route_design -nets` when local repair is appropriate. |
| `edit_log` | `list<object>` | project-derived | stable | Required for rejection analysis and possible replay. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `create_cell` | command-specific cell args | cell object/state | verified | `mutates_netlist` |
| `create_net` | `<name>` | net object/state | verified | `mutates_netlist` |
| `connect_net` | `-net <net> <pins>` | connectivity mutation | verified | `mutates_netlist`, `mutates_routing` |
| `disconnect_net` | `-net <net> <pins>` | connectivity mutation | verified | `mutates_netlist`, `mutates_routing` |
| `remove_cell` | `<cell>` | removed cell | verified | `mutates_netlist`, `mutates_placement`, `mutates_routing` |
| `remove_net` | `<net>` | removed net | verified | `mutates_netlist`, `mutates_routing` |

## Input state
- Open DCP
- Small, explicit edit plan already defined

## Output
- Modified logical/physical connectivity
- Potentially damaged local placement or routing that must be repaired

## Machine-readable parsing notes
- Record edited cells, nets, and touched endpoints explicitly.
- Track the changed-net list so `route_design -nets` can target the repair scope.

## Failure modes
- Pin or net names resolve ambiguously.
- Connectivity mutation leaves unrouted or illegal net state.
- Small intended edit expands into broader placement/routing disruption.

## Caveats
- Direct ECO editing is powerful but easy to misuse.
- If the change stops being tiny, switch back to RapidWright for generation and let Vivado handle repair and validation.

## Example Tcl pattern
```tcl
disconnect_net -net old_net [get_pins u_sink/D]
connect_net -net new_net [get_pins u_sink/D]
```

## Sources
- AMD UG835: `create_cell`, `create_net`, `connect_net`, `disconnect_net`, `remove_cell`, `remove_net`, `route_design`

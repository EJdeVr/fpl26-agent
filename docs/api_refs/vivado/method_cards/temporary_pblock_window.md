# Temporary pblock window

## Purpose
Constrain a local repair or optimization region temporarily, then remove the constraint if it is not intended for promotion.

## Project use
Useful when a critical path family is spatially localized and you want to keep the optimizer from disturbing the rest of the device.

## Relevant Vivado Tcl commands / options / properties
- `create_pblock`
- `resize_pblock`
- `add_cells_to_pblock`
- `remove_cells_from_pblock`
- `delete_pblock`
- `CONTAIN_ROUTING`
- `EXCLUDE_PLACEMENT`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `pblock_name` | `string` | yes | verified | Use a generated temporary name to avoid collisions. |
| `bounds` | `string` | yes | verified | Region syntax such as clock-region or site ranges. |
| `cells` | `object_collection` | yes | verified | Resolved cells attached to the pblock. |
| `contain_routing` | `bool` | no | verified | Pblock property when local routing containment is intended. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `pblock` | Vivado pblock `object` | verified | object | Temporary constraint object. |
| `cleanup_state` | `bool` | project-derived | stable | Track whether pblock was deleted before promotion. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `create_pblock` | `<name>` | pblock `object` | verified | `mutates_constraints` |
| `resize_pblock` | `<pblock> -add <bounds>` | resized pblock | verified | `mutates_constraints` |
| `add_cells_to_pblock` | `<pblock> <cells>` | pblock membership change | verified | `mutates_constraints` |
| `remove_cells_from_pblock` | `<pblock> <cells>` | pblock membership change | verified | `mutates_constraints` |
| `delete_pblock` | `<pblock>` | removed pblock | verified | `mutates_constraints` |

## Input state
- Open DCP
- Cell set or region bounds already identified

## Output
- Temporary local floorplanning constraint

## Machine-readable parsing notes
- Persist pblock name, bounds, attached cells, and whether the pblock was deleted before promotion.

## Failure modes
- Bounds syntax is invalid for the target device.
- Pblock overconstrains placement or routing and worsens QoR.
- Temporary pblock is accidentally left in a promoted checkpoint.

## Caveats
- Tight pblocks can make routing worse.
- Leaving a temporary pblock behind can change the promoted design unintentionally.

## Example Tcl pattern
```tcl
create_pblock p_opt_local
resize_pblock [get_pblocks p_opt_local] -add {CLOCKREGION_X1Y2:CLOCKREGION_X1Y3}
add_cells_to_pblock [get_pblocks p_opt_local] [get_cells {u0/u1/*}]
```

## Sources
- AMD UG835: `create_pblock`, `resize_pblock`, `add_cells_to_pblock`, `delete_pblock`
- AMD UG903: pblock properties and usage

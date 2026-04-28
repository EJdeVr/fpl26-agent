# Local placement repair

## Purpose
Legalize or repair a small number of moved cells after an ECO.

## Project use
This covers the boundary where a candidate is still small enough to repair directly in Vivado rather than regenerating it from scratch.

## Relevant Vivado Tcl commands / options / properties
- `place_cell`
- `unplace_cell`
- `place_design -incremental`
- `lock_design`
- `set_property LOC`
- `set_property BEL`
- `get_property IS_LOC_FIXED`
- `get_property IS_BEL_FIXED`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `cell_name` | `string` | yes | verified | Resolve with `get_cells` before mutation. |
| `target_loc` | `string` | as needed | verified | `LOC` site or placement target, depending on command form. |
| `target_bel` | `string` | as needed | verified | Optional BEL target. |
| `was_fixed` | `bool` | recommended | verified | Capture `IS_LOC_FIXED`/`IS_BEL_FIXED` before edits. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `updated_placement` | Vivado design state | verified | state | Must be legalized and signoff-checked. |
| `touched_cells` | `list<string>` | project-derived | stable | Candidate metadata for rollback/repair scope. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `place_cell` | `<cell> <placement>` | mutated placement | verified | `mutates_placement` |
| `unplace_cell` | `<cell>` | mutated placement | verified | `mutates_placement` |
| `place_design` | `-incremental` | legalized placement state | verified | `mutates_placement` |
| `lock_design` | installed-version-specific args | fixed/locked state | partial | `mutates_placement` |
| `set_property LOC/BEL` | `<value> <cell>` | property mutation | verified | `mutates_placement` |

## Input state
- Open DCP
- Cells to move or legalize identified

## Output
- Updated placement state

## Machine-readable parsing notes
- Log cell name, target `LOC`, target `BEL`, and whether placement was fixed before or after the move.
- Track which cells were explicitly touched so the wrapper can avoid broad reloads when unnecessary.

## Failure modes
- Cell name resolves to zero or multiple cells.
- Requested LOC/BEL is incompatible or already occupied.
- Fixed placement prevents legal repair.
- Placement repair damages routing and requires route repair.

## Caveats
- Overconstraining fixed placement can block legal repair.
- Exact `lock_design` usage should be rechecked per Vivado version.

## Example Tcl pattern
```tcl
place_cell my_cell SLICE_X10Y20/A6LUT
```

## Sources
- AMD UG835: `place_cell`, `unplace_cell`, `place_design`, `lock_design`
- AMD UG912: `LOC`, `BEL`, `IS_LOC_FIXED`, `IS_BEL_FIXED`

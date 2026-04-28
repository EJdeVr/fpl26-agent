# Pblocks and Constraints

## Purpose
Use temporary local floorplanning constraints to bound repair or optimization work without accidentally polluting the promoted checkpoint.

## Verified commands and properties
- `create_pblock`
- `resize_pblock`
- `add_cells_to_pblock`
- `remove_cells_from_pblock`
- `delete_pblock`
- Pblock properties:
  - `CONTAIN_ROUTING`
  - `EXCLUDE_PLACEMENT`

## Project use
- Build a temporary local region around a critical path family or an ECO neighborhood.
- Re-place or repair inside that region while preserving the rest of the routed design as much as possible.
- Remove the temporary pblock before promotion unless it is intentionally part of the final solution.

## Common pattern
1. `create_pblock`
2. `resize_pblock` to the target site range or clock-region window
3. `add_cells_to_pblock`
4. run local place or physopt step
5. evaluate timing and legality
6. `remove_cells_from_pblock` or `delete_pblock` if the constraint was temporary

## Caveats
- Overly tight pblocks can make timing or legalization worse.
- `CONTAIN_ROUTING` can be useful for containment experiments, but it also raises routing-risk; use it only when intentional.
- Temporary constraints should be tracked explicitly so they are not left behind accidentally in a promoted DCP.

## Sources
- AMD UG835, `create_pblock`, `resize_pblock`, `add_cells_to_pblock`, `remove_cells_from_pblock`, `delete_pblock`
- AMD UG903, pblock usage and pblock properties
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/create_pblock
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/resize_pblock

# ECO Placement and Legalization

## Purpose
Capture the small-edit Vivado commands that matter after local ECOs: direct netlist edits, cell placement, legalization, and lock control.

## Verified commands
- `place_cell`
- `unplace_cell`
- `place_design`
- `lock_design`
- `create_cell`
- `create_net`
- `connect_net`
- `disconnect_net`
- `remove_cell`
- `remove_net`

## Verified properties
- `LOC`
- `BEL`
- `IS_LOC_FIXED`
- `IS_BEL_FIXED`

## Project use
- Keep direct Vivado ECO edits small and local.
- Use Vivado-side edits when the operation is tiny and the goal is immediate legal repair or validation.
- Prefer RapidWright for heavier candidate generation and structural experimentation.

## Good patterns
- Directly place or move a small number of cells with `place_cell`.
- Clear a problematic placement with `unplace_cell`.
- Re-run `place_design -incremental` when a broader but still localized placement repair is needed.
- Use `lock_design` and fixed-placement properties carefully when preserving known-good implementation regions.

## Legality guidance
- After direct ECO edits:
  1. place or legalize changed cells
  2. reroute damaged nets
  3. run route-status, DRC, hold, and pulse-width gates
- Fixed placement can help preserve a good region, but it can also block local repair if overused.

## Caveats
- Exact `lock_design` sub-options should be checked in the installed UG835 before automation depends on a specific lock level.
- Direct `connect_net` and `disconnect_net` usage is powerful but risky; a bad ECO can leave partially connected or unroutable logic.
- If a candidate needs many netlist edits, it is usually a better RapidWright job followed by Vivado repair.

## Sources
- AMD UG835, `place_cell`, `unplace_cell`, `place_design`, `lock_design`, `create_cell`, `create_net`, `connect_net`, `disconnect_net`, `remove_cell`, `remove_net`
- AMD UG912, `LOC`, `BEL`, `IS_LOC_FIXED`, `IS_BEL_FIXED`
- AMD UG904, incremental place and ECO repair context

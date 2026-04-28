# Method Cards

Focused Vivado operation notes for the likely building blocks of the future optimizer.

## Cards
- [`checkpoint_loop.md`](./checkpoint_loop.md)
- [`contest_clock_fmax.md`](./contest_clock_fmax.md)
- [`timing_path_export.md`](./timing_path_export.md)
- [`route_legality_gate.md`](./route_legality_gate.md)
- [`pulse_width_and_hold_gate.md`](./pulse_width_and_hold_gate.md)
- [`selective_route_repair.md`](./selective_route_repair.md)
- [`post_route_physopt.md`](./post_route_physopt.md)
- [`local_placement_repair.md`](./local_placement_repair.md)
- [`temporary_pblock_window.md`](./temporary_pblock_window.md)
- [`clock_tighten_restore.md`](./clock_tighten_restore.md)
- [`candidate_signoff.md`](./candidate_signoff.md)
- [`vivado_eco_net_edits.md`](./vivado_eco_net_edits.md)
- [`one-card-per-important-command-or-operation.md`](./one-card-per-important-command-or-operation.md)

## Conventions
- `verified`: confirmed from official AMD docs reviewed for this database.
- `partial`: command family is confirmed, but some exact options or workflow details still need installed-version checks.
- `unverified`: plausible or observed indirectly, but not strong enough for blind automation.
- Contract blocks use the shared conventions in [`../../CONTRACTS.md`](../../CONTRACTS.md).
- Attach verification status to exact commands, options, and properties where possible; Vivado Tcl details should not be inferred from similar commands.

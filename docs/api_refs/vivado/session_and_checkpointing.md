# Session and Checkpointing

## Purpose
Keep a persistent Vivado process alive, load routed checkpoints, recover from failed edits, write candidate DCPs, and coordinate promoted bests without losing the implementation context.

## Verified commands and objects
- `open_checkpoint <file.dcp>`
- `write_checkpoint <file.dcp>`
- `write_edif -force -security_mode all <file.edn>`
- `close_design`
- `current_design`
- `read_xdc`
- `write_xdc`
- `set_param general.maxThreads`
- `get_param general.maxThreads`
- `get_files -of_objects [current_design]` as a useful inspection pattern from Tcl scripting flows

## Project use
- Open the baseline implemented DCP once.
- After each rejected candidate, `close_design` and `open_checkpoint` the last known-good DCP instead of trying to manually undo many edits.
- Keep a distinct path for:
  - scratch DCPs from RapidWright
  - current candidate DCPs under Vivado repair
  - official promoted best DCP
- P5.5 lifecycle may keep a current design resident after mutation or validation. In that case, logical EDIF evidence can be exported from the current design with `write_edif -force -security_mode all` without reopening a DCP, but only when lifecycle state proves the current design belongs to the saved candidate or clean-best generation.
- Project checkpoint wrappers should close any existing current design through a checked `close_design` step before literal `open_checkpoint <file.dcp>`. A close failure is a fail-closed open-checkpoint error, not permission to reuse the existing design.
- If temporary constraints are injected during exploration, write them separately with `write_xdc` or track the exact property mutations so the promoted DCP can be restored cleanly.

## Persistent session notes
- The persistent-session part is mostly process management outside Tcl. UG835 documents Tcl-shell and batch usage, but this doc set does not pin exact launcher flags beyond the Tcl commands above.
- UG894 warns that Vivado object handles do not stay valid across design reloads. Future wrappers should reacquire clocks, nets, cells, and timing paths after every `open_checkpoint` or major design reset.
- Use Tcl `catch { ... } resultDict` around mutating sequences and log both the failing command and Vivado messages before reloading a clean checkpoint.
- Machine-readable Tcl status rows must use fixed record names/fields and encoded values; raw paths or messages containing `$`, brackets, quotes, spaces, or backslashes must not be embedded inside double-quoted `puts` strings. Command arguments use conservative braced Tcl words and reject `{`, `}`, LF, and CR before script construction.
- Thread budget setup is a session-start concern: apply `set_param general.maxThreads <N>` once after the Tcl shell is responsive, then query `get_param general.maxThreads` and log the accepted value before running implementation commands such as `phys_opt_design` or `route_design`.

## Good patterns
- Baseline load: `open_checkpoint`
- Scratch intake from RapidWright: `close_design`, `open_checkpoint scratch.dcp`
- Candidate archival: `write_checkpoint candidate_00017.dcp`
- Official promotion: `CheckpointLifecycle.promote_saved_candidate(...)` for lifecycle-proven candidates, or `CheckpointManager.promote(...)` for path-based fallback. These project primitives own `official_output.dcp` mutation, identity verification, and engine reload/reconciliation.
- Logical equivalence evidence: close any open design, `open_checkpoint candidate_or_best.dcp`, then `write_edif -force -security_mode all evidence.edn` so the caller can hash logical netlist content rather than checkpoint bytes.
- Lifecycle-proven current-design logical evidence: confirm `current_design` is non-empty, then `write_edif -force -security_mode all evidence.edn`; do not use this pattern without higher-level state proof.

## Constraints handling
- DCPs carry the active implementation state, including constraints already applied to the design.
- `read_xdc` is the standard way to add extra XDC constraints into the open design.
- `write_xdc` is useful when temporary constraints need to be captured explicitly rather than only living inside the written DCP.

## Failure-recovery guidance
- Treat failed Tcl mutations as contaminated state unless the failure is clearly read-only.
- Prefer reload over ad hoc undo once routing, placement, or clock constraints have been mutated.
- Reacquire objects after reload: clocks, cells, nets, pins, timing paths, pblocks.
- Current-design EDIF export is read-only evidence extraction, but a failed export does not prove the current design is safe; callers should fail closed or fall back to explicit path-based export.
- Path-based logical EDIF export reopens the requested checkpoint and therefore invalidates any lifecycle proof about a loaded candidate. Loaded-current exact hash must have the current-best/before fingerprint available before mutation, or it must fail closed/fall back before relying on current-design after export.

## Search handles
- `open_checkpoint`
- `write_checkpoint`
- `write_edif`
- `close_design`
- `catch`
- `write_xdc`
- `set_param general.maxThreads`
- `get_param general.maxThreads`

## Sources
- AMD UG835, `open_checkpoint`, `write_checkpoint`, `close_design`, `read_xdc`, `write_xdc`, `current_design`
- AMD UG894, Tcl scripting object-lifetime and batch/shell workflow guidance
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/open_checkpoint
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/write_checkpoint
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/write_edif
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/close_design

# P5.5 phase exit signoff

Updated: 2026-05-08

Post-P5 note: this signoff is still the checkpoint-lifecycle baseline, but the later completed P5 implementation changed the equivalence hot path for P5 physical-only recipes from exact logical hash to validated `RECIPE_CERTIFICATE`. The P5.5 current-design EDIF path remains valid for `EXACT_LOGICAL_HASH` actions and fallback/audit use.

## Current Phase 5.5 State
- P5.5 is the checkpoint lifecycle optimization layer inserted after P5 seam 1 and seam 2, before the remaining P5 selective-reroute seams.
- `official_output.dcp` remains the durable contest-facing best checkpoint on disk.
- Vivado and RapidWright may remain on a lifecycle-proven working-best or saved-candidate generation instead of reopening `official_output.dcp` by habit.
- Low-level `VivadoSession.open_checkpoint(...)` and `RWWorkerClient.reload_from(...)` remain literal and fail closed; there is no hidden smart-open behavior.
- P5 physopt now uses the optimized lifecycle path: load working best once, mutate current Vivado design, save the candidate, validate the loaded candidate when lifecycle proof is valid, and promote without reloading Vivado.
- Path-based fallback remains available when lifecycle proof is missing, stale, or unknown.

## Important Phase Decisions
- Checkpoint load minimization is owned by `CheckpointLifecycle`, not by low-level session shortcuts.
- Candidate state is tracked by generation, file identity, engine role, candidate ID, source engine, and output source.
- P5.5 supports Vivado-current saved candidates for physopt and, at P5.5 exit, explicitly failed closed for RW-current, hybrid, external-DCP, or clean-reload-before-execution contract surfaces reserved for later phases. Later P5 selective reroute added a reviewed hybrid lifecycle path.
- Exact logical hash may export the after EDIF from the current Vivado design only when lifecycle proof is valid and the before/current-best fingerprint cache is already valid. Current P5 physical-only recipes normally use recipe certificates instead of this path.
- Promotion persists the saved candidate to `official_output.dcp` through lifecycle or checkpoint-manager primitives and verifies file identity.
- A promoted-candidate persistence failure raises `PromotionPersistenceError`; official output and lifecycle/tool state remain promoted, and the controller stops rather than returning a misleading rejected result.
- API refs now distinguish Vivado candidate archival via `write_checkpoint` from project-owned official promotion.

## Validation And Rollback State
- Initial P5.5 load creates a working-best copy and opens/reloads it once in Vivado and RapidWright.
- Vivado-only rejection restores Vivado from the clean working best and does not reload RapidWright when RW remained clean for the same generation.
- Vivado-only promotion keeps Vivado resident on the promoted design and reloads RapidWright once because RW missed the Vivado mutation.
- Post-promotion feature extraction uses lifecycle-proven clean best state and does not call another full engine reload.
- Path fallback reconciles lifecycle state after successful rollback or promotion; failed reconciliation marks lifecycle unknown and fails closed.

## Acceptance Evidence
- Focused P5.5 regression passed: 107 tests and 3 subtests across lifecycle, promotion gate, Vivado session, equivalence, physopt, and controller integration.
- Full unit discovery passed: 258 tests and 63 subtests.
- Full integration discovery passed: 27 tests, 8 skipped, and 2 subtests.
- Opt-in real Vivado smoke skipped cleanly: 3 skipped because the required real-tool environment variables were not set.
- Docs tests now reject stale guidance that would make official promotion look like a direct Vivado `write_checkpoint` operation.

## Boundaries Held
- No selective reroute implementation was added in P5.5.
- No Java edit-service expansion, RW-current mutation lifecycle, topology-changing certificates, P6/P7/P8/P9/P10 behavior, runtime LLM, bandit/history policy, or `clockopt.once` admission was introduced in P5.5. Later P5 added selective-reroute Java route-damage support and P5 physical-only certificates without adding topology-changing certificate semantics.
- Vivado remains the authority for timing, legality, hold, pulse width, and promotion signoff.
- RapidWright features remain analysis support only, not signoff or equivalence evidence.
- Checkpoint SHA-256 remains file identity/stale-cache evidence, not logical equivalence.

## Remaining Risks And Handoff Notes
- Live Vivado/RapidWright lifecycle proof remains opt-in evidence. The current signoff rests on unit and fake integration coverage unless a real-tool smoke environment is configured.
- Historical note: at P5.5 exit, P5 selective reroute was expected to resume at seam 3 using `P5.5_dcp_load_optimization.md` and the updated P5 resume note as the checkpoint/load baseline. P5 seams 3-5 and the later equivalence/reroute hardening were completed; see `P5_phase_exit_signoff_2026-05-05.md` for current Phase 5 status.
- Future RW/hybrid recipes must implement their own lifecycle transitions before relying on reserved RW-current or clean-reload contract fields.

## Remaining Checkpoint
- Phase 5.5 is safe to treat as signed off as the lifecycle baseline for completed Phase 5 and later Vivado-current physical recipes, subject to normal human review of this signoff and the skipped real-tool smoke limitation above.

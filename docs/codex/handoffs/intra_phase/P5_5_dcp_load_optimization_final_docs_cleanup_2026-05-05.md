# P5.5 DCP load optimization final docs cleanup

## Scope completed
- Removed stale Vivado API-ref wording that described successful official promotion as a direct Vivado `write_checkpoint` step.
- Strengthened `tests/unit/test_docs_p55_api_refs.py` so the stale direct-promotion phrases fail the docs test if reintroduced.
- Removed the brittle source-inspection-only controller test after confirming existing controller integration tests prove the relevant open/reload behavior.
- Added a small resume note to the P5 phase brief so continuing from P5 seam 3 uses the P5.5 lifecycle model rather than the older unconditional scratch/reload model.

## Why it changed
- P5.5 official-output promotion is owned by `CheckpointLifecycle.promote_saved_candidate(...)` or path-based `CheckpointManager.promote(...)`.
- Vivado `write_checkpoint` remains valid for candidate archival/save operations, but direct Vivado-session writes to the durable best path would bypass lifecycle state, identity verification, and minimal reload accounting.
- The old source-inspection test asserted implementation spelling rather than optimizer behavior; load-count and reload-count integration tests already cover the contract directly.
- The original P5 brief predated P5.5 and still contained wording that could mislead the next selective-reroute seam into reopening official-derived scratches and reloading both engines by habit.

## Files changed
- `docs/api_refs/vivado/dcp_promotion_signoff.md`
- `docs/api_refs/vivado/method_cards/candidate_signoff.md`
- `docs/api_refs/vivado/session_and_checkpointing.md`
- `docs/codex/phase_briefs/P5_initial_recipe_portfolio.md`
- `tests/unit/test_docs_p55_api_refs.py`
- `tests/unit/test_controller_p55_source.py` (deleted)
- `docs/codex/handoffs/intra_phase/P5_5_dcp_load_optimization_final_docs_cleanup_2026-05-05.md`
- `docs/codex/handoffs/signoffs/P5_5_phase_exit_signoff_2026-05-05.md`

## Exact stale guidance removed
- "If all gates pass ... `write_checkpoint` the promoted DCP."
- "Official promotion: `write_checkpoint best_current.dcp`."
- "`promoted_checkpoint` ... From `write_checkpoint`."
- Example Tcl that wrote `promoted_best.dcp` after local signoff checks.

## Replacement guidance
- Candidate archival may use Vivado `write_checkpoint`.
- Official promotion goes through `CheckpointLifecycle.promote_saved_candidate(...)` when lifecycle proof shows Vivado is already on the saved candidate.
- Path-based fallback promotion goes through `CheckpointManager.promote(...)`.
- Promotion primitives own durable `official_output.dcp` mutation, identity verification, and engine reload/reconciliation.
- Continuing P5 seam 3 should use P5.5 working-best/candidate lifecycle state and reload only dirty/stale required engines.

## Tests run
- `python -m pytest -p no:cacheprovider tests/unit/test_docs_p55_api_refs.py -q` (4 passed, 3 subtests passed)
- `python -m pytest -p no:cacheprovider tests/integration/test_controller_phase5_physopt.py -q` (7 passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_checkpoint_lifecycle.py tests/unit/test_promotion_gate.py tests/unit/test_vivado_session.py tests/unit/test_equivalence.py tests/unit/test_physopt_portfolio.py tests/integration/test_controller_phase5_physopt.py -q` (107 passed, 3 subtests passed)
- `python -m pytest -p no:cacheprovider tests/unit -q` (258 passed, 63 subtests passed)
- `python -m pytest -p no:cacheprovider tests/integration -q` (27 passed, 8 skipped, 2 subtests passed)
- `python -m pytest -p no:cacheprovider tests/integration/test_vivado_real_smoke.py -q` (3 skipped)

## Real-tool facts
- Real Vivado/RapidWright smoke tests skipped because the opt-in environment variables were not set.
- This cleanup does not claim new live-tool evidence.

## Open risks
- P5.5 still relies on unit and fake integration evidence for load-count behavior unless a user configures opt-in real-tool smoke.
- Remaining original P5 selective reroute seams must be implemented against the P5.5 lifecycle model, not the older path-based wording.

## Next smallest task
- Resume original P5 at seam 3: selective reroute scope planning and bounded route Tcl contract, using P5.5 lifecycle/checkpoint ownership as the baseline.

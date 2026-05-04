# P4 QA Follow-Up: Cleanup And Schema Consistency - 2026-05-04

## Scope
- Narrow follow-up to the P4 QA hardening pass.
- Covered rollback/reload cleanup failure semantics, candidate/equivalence schema consistency constraints, and controller abort behavior after failed rollback.
- No Phase 5+ recipes, policy widening, bandits, LLM calls, or architecture redesign.

## Files Changed
- `src/fpl26_agent/validation/checkpoint_manager.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `schemas/candidate_result.schema.json`
- `schemas/equivalence_result.schema.json`
- `tests/unit/test_checkpoint_manager.py`
- `tests/unit/test_promotion_gate.py`
- `tests/golden/test_candidate_result_schema.py`
- `tests/integration/test_controller_baseline.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Outcome
- Rejected-scratch cleanup now fails closed: rollback/reload failures raise `RejectionCleanupError` and no normal rejected `CandidateResult` is returned or persisted with a claimed `rollback_source`.
- `CheckpointManager.promote(...)` reports whether promotion restore reload also failed through `PromotionReloadError.restore_error`.
- Candidate schema now rejects contradictory promoted/rejected/baseline/equivalence field combinations.
- Equivalence schema now rejects contradictory `ok`/`outcome` combinations, non-`NOT_RUN` not-required rows, and `RECIPE_CERTIFICATE` rows with `ok=true` in P4.
- Controller integration now proves `run_phase4_control_loop(...)` aborts on rollback cleanup failure instead of continuing to a second iteration.

## Tests Run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_checkpoint_manager tests.unit.test_promotion_gate`
- `$env:PYTHONPATH='src'; python -m unittest tests.golden.test_candidate_result_schema`
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_controller_baseline tests.integration.test_promotion_gate_fake`
- `$env:PYTHONPATH='src'; python -m unittest discover tests\unit`
- `$env:PYTHONPATH='src'; python -m unittest discover tests\golden`
- `$env:PYTHONPATH='src'; python -m unittest discover tests\integration`

## Remaining Risks
- Real Vivado EDIF determinism evidence remains opt-in through `FPL26_REAL_DCP`.

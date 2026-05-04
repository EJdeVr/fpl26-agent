# P4 QA Hardening - 2026-05-04

## Scope
- Narrow Phase 4 QA pass for checkpoint promotion, promotion-gate cleanup, equivalence evidence schemas, EDIF stability evidence, and rejected scratch handling.
- No Phase 5+ recipes, policy widening, bandits, architecture redesign, or online LLM behavior added.

## Files Changed
- `src/fpl26_agent/validation/checkpoint_manager.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `schemas/candidate_result.schema.json`
- `schemas/equivalence_result.schema.json`
- `tests/unit/test_checkpoint_manager.py`
- `tests/unit/test_promotion_gate.py`
- `tests/golden/test_candidate_result_schema.py`
- `tests/integration/test_promotion_gate_fake.py`
- `tests/integration/test_controller_baseline.py`
- `tests/integration/test_vivado_real_smoke.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Outcome
- `CheckpointManager.promote(...)` now restores the previous official checkpoint if promotion reload fails.
- Promotion-gate rejection paths after scratch open/touch run rollback cleanup before persistence and delete rejected scratch checkpoints.
- Promotion reload failures now return rejected `CandidateResult` rows with `promotion_failed` instead of allowing an overwritten official checkpoint to stand.
- Candidate/equivalence schemas now reject promoted or exact-hash PASS records that lack required equivalence evidence.
- Golden fixtures now distinguish no-gain `NOT_RUN` equivalence, equivalence-failed rejection, and promoted PASS semantics.
- Added opt-in real Vivado repeated logical EDIF export stability smoke controlled by `FPL26_REAL_DCP`.

## Tests Run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_checkpoint_manager tests.unit.test_promotion_gate`
- `$env:PYTHONPATH='src'; python -m unittest tests.golden.test_candidate_result_schema`
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_vivado_real_smoke` -> skipped without `FPL26_REAL_DCP`
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_equivalence tests.integration.test_promotion_gate_fake tests.integration.test_controller_baseline`
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_checkpoint_manager tests.unit.test_promotion_gate tests.unit.test_equivalence`
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_promotion_gate_fake tests.integration.test_controller_baseline`
- `$env:PYTHONPATH='src'; python -m unittest discover tests\unit`
- `$env:PYTHONPATH='src'; python -m unittest discover tests\golden`
- `$env:PYTHONPATH='src'; python -m unittest discover tests\integration`

## Remaining Risks
- The stronger EDIF determinism evidence is opt-in real-tool smoke rather than always-on CI proof because Vivado availability is environment-dependent.
- If both promotion restore reload and later rollback reload fail, the gate still records best-effort cleanup semantics; external tool logs remain necessary for root-cause debugging.

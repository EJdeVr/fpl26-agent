# P4 Runtime-Safety Optimizations - 2026-05-04

## Scope completed
- Added a P4-safe `OfficialLogicalFingerprintCache` for the current official checkpoint logical EDIF fingerprint.
- Kept checkpoint identity `{path, byte_count, sha256}` as a stale-cache guard only; exact equivalence remains before/after logical EDIF hash comparison.
- Reused cached official fingerprints only when identity matches and cached raw/canonical EDIF evidence still exists; scratch candidates are always exported and hashed.
- Wired the cache through `run_promotion_gate(...)` and `run_phase4_control_loop(...)`.
- Preserved cache after rejection/rollback, updated it from promoted candidate evidence after successful promotion when safe, and invalidated it when promoted evidence is not safe to reuse.
- Added optional `PromotionGateRequest.fast_gate_evidence` consumption. Provided evidence still requires scratch-open first and is reject-only in P4; failing evidence can reject early, while clean evidence is advisory at most and still requires current-scratch Vivado fast-gate validation.
- Did not add recipes, batching, lazy rollback, stop rules, bandit logic, LLM logic, Java edit behavior, Tcl preset changes, or P5+ behavior.

## Files changed
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `src/fpl26_agent/controller.py`
- `tests/unit/test_equivalence.py`
- `tests/unit/test_promotion_gate.py`
- `tests/integration/test_controller_baseline.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`

## Commands and tests run
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\validation\equivalence.py src\fpl26_agent\validation\promotion_gate.py src\fpl26_agent\controller.py tests\unit\test_equivalence.py tests\unit\test_promotion_gate.py tests\integration\test_controller_baseline.py` -> passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_equivalence tests.unit.test_promotion_gate` -> 38 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_promotion_gate_fake tests.integration.test_controller_baseline` -> 10 tests passed.

## Observed facts
- Two exact-hash comparisons against unchanged official output export official EDIF once and scratch EDIF for each candidate.
- Changing official checkpoint identity forces a new official EDIF export.
- Missing cached raw/canonical evidence causes a rebuild path rather than a silent pass.
- Rejection after equivalence keeps the official cache when rollback succeeds.
- Successful promotion updates the official cache from promoted candidate after-fingerprint evidence, avoiding a repeated official export on the next candidate.
- Provided clean fast-gate evidence does not bypass `run_fast_gate()` in P4; a live current-scratch Vivado fast-gate failure still rejects before timing/equivalence.
- Provided failing route/hold/pulse evidence rejects before timing/equivalence and rolls back.
- Scratch-open failure ignores provided fast-gate evidence and rolls back.

## Open risks
- Real Vivado runtime improvement from official EDIF cache reuse remains to be measured on benchmark-scale DCPs; unit and fake integration tests cover the safety semantics.
- Cache update after promotion depends on the exact-hash artifact's `after` evidence payload; if that evidence is unavailable or malformed, the cache invalidates and the next candidate pays the official export cost.

## Next smallest bounded task
- Run the full requested unit/golden/integration suites and address only P4-regression failures, if any.

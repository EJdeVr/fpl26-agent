# P4 seam 1 handoff: result contracts and artifact conventions

## Scope completed
- Expanded `CandidateResult` from the P1 baseline shape into the P4 candidate-attempt contract with action identity, action params, scratch/official paths, before/after contest metrics, Fmax/WNS deltas, gate evidence, promotion/rejection provenance, and equivalence summary fields.
- Added concrete `EquivalenceResult` serialization and `schemas/equivalence_result.schema.json` with stable P4 reason codes.
- Added append-only candidate/equivalence JSON record helpers and compact regression JSONL logging under the P4 artifact convention.
- Updated repo memory for created files, interface contracts, artifact paths, and P4 seam 1 test coverage.

## Files changed
- `src/fpl26_agent/types.py`
- `schemas/candidate_result.schema.json`
- `schemas/equivalence_result.schema.json`
- `src/fpl26_agent/history/__init__.py`
- `src/fpl26_agent/history/candidate_store.py`
- `src/fpl26_agent/history/regression_log.py`
- `tests/unit/test_candidate_result.py`
- `tests/unit/test_equivalence.py`
- `tests/unit/test_history_artifacts.py`
- `tests/golden/test_candidate_result_schema.py`
- `docs/codex/repo_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/dependency_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/open_issues_ledger.md`

## Commands and tests run
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\types.py src\fpl26_agent\history\candidate_store.py src\fpl26_agent\history\regression_log.py tests\unit\test_candidate_result.py tests\unit\test_equivalence.py tests\unit\test_history_artifacts.py tests\golden\test_candidate_result_schema.py` -> passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_candidate_result tests.unit.test_equivalence tests.unit.test_history_artifacts tests.golden.test_candidate_result_schema` -> 16 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\unit; python -m unittest discover tests\golden` -> 131 unit tests and 14 golden tests passed.

## Observed facts
- `CandidateResult.baseline(...)` remains schema-valid with explicit `NOT_RUN` equivalence fields and now serializes baseline before/after metrics as identical values with zero deltas.
- Candidate records and `regressions.jsonl` are rooted at `artifacts/runs/<benchmark_id>/<run_id>/`.
- Equivalence evidence paths are rooted at `artifacts/equivalence/<benchmark_id>/<run_id>/`.
- The worktree had substantial pre-existing P3/doc/config changes before this seam; only the files above are part of this seam.

## Open risks
- Seam 1 does not implement logical fingerprint extraction or equivalence validation; O04 remains P4-owned for seam 2.
- Seam 1 does not implement fast gate, promotion gate, policy ranking, or controller loop execution.
- Separate review is still required before merge because the seam touches schema and equivalence result contracts.

## Next smallest bounded task
- P4 seam 2: implement the exact logical fingerprint and equivalence engine, make `EXACT_LOGICAL_HASH` real, and keep `RECIPE_CERTIFICATE` fail-closed until P6 certificate validation exists.

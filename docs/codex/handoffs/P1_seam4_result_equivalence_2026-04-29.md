# P1 seam 4 handoff: result schema and equivalence placeholder

## Scope completed
- Added the P1 shared result model in `src/fpl26_agent/types.py`.
- Added `schemas/candidate_result.schema.json` as the schema mirror for baseline candidate serialization.
- Added the Phase 1 equivalence placeholder API in `src/fpl26_agent/validation/equivalence.py`.
- Connected `BaselineRunResult.to_candidate_result()` so the baseline harness can serialize a schema-valid baseline result.
- Added focused unit and golden tests for result serialization, required equivalence fields, and placeholder equivalence taxonomy.

## Contract notes
- `CandidateResult` schema version is `1`.
- Baseline candidates serialize with `candidate_id="baseline"`, `outcome="BASELINE"`, `promoted=false`, and `rollback_source=null`.
- Baseline equivalence fields are explicit and non-optional: `equivalence_required=false`, `equivalence_mode="NOT_RUN"`, `equivalence_ok=null`, `equivalence_outcome="NOT_RUN"`, and `equivalence_artifact_path=null`.
- Placeholder outcomes for later phases are present only as taxonomy: `PHYSICAL_ONLY_REQUIRED` and `CERTIFICATE_REQUIRED`. No logical hash or certificate validation was implemented in P1.

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 29 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 3 tests, 1 skipped.
- `$env:PYTHONPATH='src'; python -m py_compile src/fpl26_agent/types.py src/fpl26_agent/validation/equivalence.py src/fpl26_agent/controller.py tests/unit/test_candidate_result.py tests/unit/test_equivalence.py tests/golden/test_candidate_result_schema.py` -> passed.

## Phase-boundary guardrails
- No RapidWright worker, feature extraction, policy, recipe, promotion gate, or history subsystem was introduced.
- `schemas/equivalence_result.schema.json` remains deferred to P4 as planned.
- Existing user-edited repo-memory/docs files remain dirty outside this seam and should not be reverted.

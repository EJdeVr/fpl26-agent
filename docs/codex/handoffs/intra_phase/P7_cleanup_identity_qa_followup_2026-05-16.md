# P7 cleanup identity QA follow-up - 2026-05-16

## Scope
- Fixed P7 seam 6/7 cleanup hardening after QA review.
- No changes to `tools/phase7/run_recipe_portfolio_benchmark.py`.
- Movement proof remains audit-only. Exact logical hash plus Vivado signoff remains the only promotion authority for P7 movement attempts.

## Changes
- `src/fpl26_agent/recipes/detour_local_move.py`
  - Failed Vivado repair now attempts failed-stage movement-proof writing in a guarded block.
  - If failed proof writing raises, the recipe still restores direct-harness RW/Vivado engines and returns a structured `movement_proof_write_failed` result preserving repair-failure evidence.
  - Direct cleanup now requires RW reload responses to include path/current_path, integer byte_count, and sha256 identity proof, and rejects missing, malformed, or mismatched fields.
- `src/fpl26_agent/controller.py`
  - Recipe execution after `CheckpointLifecycle.mark_recipe_started(...)` is now inside the same cleanup protection as result/provenance/promotion-request setup.
  - If a recipe raises before producing a result, lifecycle rejection restore and scratch discard run before the exception is re-raised.
- Tests
  - Added unit coverage for failed repair plus proof-write failure cleanup.
  - Added unit coverage for missing and mismatched RW reload identity during direct cleanup.
  - Added controller integration coverage for unexpected recipe exceptions after lifecycle dirty marking.
- Repo memory
  - Updated dependency/repo/test inventories to describe the current seam 7 implemented movement-action state and cleanup evidence.

## Verification
- `python -m py_compile src/fpl26_agent/recipes/detour_local_move.py src/fpl26_agent/controller.py tests/unit/test_detour_local_move.py tests/integration/test_controller_phase7_detour_move.py` -> passed.
- `python -m pytest tests/unit/test_detour_local_move.py -q` -> `14 passed, 3 subtests passed`.
- `python -m pytest tests/integration/test_controller_phase7_detour_move.py -q` -> `5 passed, 2 subtests passed`.
- `python -m py_compile src/fpl26_agent/recipes/detour_local_move.py tests/unit/test_detour_local_move.py` -> passed.
- `python -m pytest tests/unit/test_policy_actions.py -q` -> `17 passed, 37 subtests passed`.
- Final unit slice: `python -m pytest tests/unit/test_controller_phase7.py tests/unit/test_policy_actions.py tests/unit/test_detour_local_move.py tests/unit/test_history_artifacts.py -q` -> `42 passed, 46 subtests passed`.
- Final integration slice: `python -m pytest tests/integration/test_controller_phase7_detour_move.py tests/integration/test_rw_worker_lifecycle.py -q` -> `10 passed, 6 subtests passed`.

## Remaining Risks
- No Vivado/RapidWright real-tool benchmark was run for this cleanup-only follow-up.
- Movement proof remains audit/provenance evidence and is not a substitute for exact logical equivalence or Vivado route/hold/pulse/timing signoff.

# P7 seam 1 handoff: contracts, presets, and proof shape

## Scope Completed
- Added complete `move.detour_guided` and `move.detour_guided_fence_aware` presets with explicit P7 movement params.
- Added `src/fpl26_agent/recipes/detour_local_move.py` as the contract-only P7 movement surface:
  - normalized params and action-specific hard caps
  - cap reason tags
  - plan/apply/proof dataclasses
  - `detour-move-plan-sha256`, `detour-move-scope-sha256`, and `detour-move-proof-sha256` helpers
  - movement proof schema validation
- Added `schemas/movement_proof.schema.json` for audit-only `detour_physical_move_v1` movement proof artifacts.
- Added `CandidateStore.write_movement_proof(...)` for append-only movement proof artifacts under the run artifact directory.
- Kept both P7 movement actions `ImplementationStatus.NOT_IMPLEMENTED` and `EXACT_LOGICAL_HASH`.

## Files Changed
- `configs/action_presets.yaml`
- `schemas/movement_proof.schema.json`
- `src/fpl26_agent/recipes/detour_local_move.py`
- `src/fpl26_agent/recipes/__init__.py`
- `src/fpl26_agent/history/candidate_store.py`
- `tests/unit/test_detour_local_move.py`
- `tests/unit/test_action_presets.py`
- `tests/unit/test_policy_actions.py`
- `tests/unit/test_history_artifacts.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile src\fpl26_agent\recipes\detour_local_move.py src\fpl26_agent\history\candidate_store.py`
- `python -m pytest tests/unit/test_detour_local_move.py tests/unit/test_action_presets.py tests/unit/test_policy_actions.py tests/unit/test_history_artifacts.py -q`
  - Result: `35 passed, 35 subtests passed`
- `python -m pytest tests/unit/test_detour_local_move.py tests/unit/test_action_presets.py tests/unit/test_policy_actions.py tests/unit/test_history_artifacts.py tests/unit/test_equivalence.py -q`
  - Result: `67 passed, 35 subtests passed`
- `python -m pytest tests/unit -q`
  - Result: `514 passed, 129 subtests passed`

## Explicit Non-Goals
- No controller entry point yet.
- No Java/RapidWright worker planning or apply endpoint yet.
- No P7 recipe execution or lifecycle integration yet.
- No mutation is enabled by this seam.
- Movement proof is not a promotion-gate recipe certificate; P7 remains exact logical hash unless a later dedicated certificate seam changes that explicitly.

## Next Smallest Task
- P7 seam 2: add `run_phase7_control_loop` as a thin explicit-phase delegate through the normal lifecycle-backed controller with `current_phase=7`, while keeping P7 movement actions non-executable until plan/apply/recipe/controller support is ready.

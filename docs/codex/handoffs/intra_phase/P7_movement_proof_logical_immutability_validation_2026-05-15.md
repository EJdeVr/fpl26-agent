# P7 movement proof logical immutability validation

## Scope Completed
- Tightened `schemas/movement_proof.schema.json` so `logical_immutability_proof.same_logical_cells`, `same_logical_nets`, and `same_logical_connectivity` must be `true`.
- Tightened `validate_movement_proof_schema(...)` to explicitly reject false or missing logical-immutability fields with a clear `ValueError` before schema validation.
- Added negative movement-proof unit coverage that recomputes `proof_digest` after setting each logical-immutability field false, proving contradictory proof evidence is rejected for the field value rather than by digest mismatch.
- Added CandidateStore artifact coverage proving contradictory movement proof is rejected before any `*.movement_proof.json` file is written.

## Files Changed
- `schemas/movement_proof.schema.json`
- `src/fpl26_agent/recipes/detour_local_move.py`
- `tests/unit/test_detour_local_move.py`
- `tests/unit/test_history_artifacts.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile src\fpl26_agent\recipes\detour_local_move.py`
  - Result: passed
- `python -m pytest tests\unit\test_detour_local_move.py -q`
  - Result: `8 passed, 3 subtests passed`
- `python -m pytest tests\unit\test_history_artifacts.py -q`
  - Result: `9 passed`
- `python -m pytest tests\unit\test_action_presets.py tests\unit\test_policy_actions.py tests\unit\test_controller_phase7.py tests\integration\test_controller_phase7_detour_move.py -q`
  - Result: `23 passed, 43 subtests passed`

## Explicit Non-Goals
- No promotion-gate logic changed.
- No controller behavior changed.
- No worker behavior changed.
- Movement proof remains audit/provenance evidence only and is not a substitute for exact logical hash or Vivado signoff.

## Next Smallest Task
- Continue with the planned P7 seam sequence; this fix only closes the contradictory logical-immutability proof acceptance gap.

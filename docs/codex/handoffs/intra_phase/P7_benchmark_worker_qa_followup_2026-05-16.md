# P7 benchmark and raw-worker QA follow-up - 2026-05-16

## Scope
- Fixed two P7 QA findings after seam 8:
  - Benchmark safety classification missed official-output mutation on zero-candidate runs.
  - Raw Java detour worker accepted fractional checkpoint `byte_count` values by truncation.
- Updated repo-memory docs for the current seam 7 implemented action state and P7 promotion-gate impact.

## Changes
- `tools/phase7/run_recipe_portfolio_benchmark.py`
  - `classify_phase7_safety(...)` now checks official-output hash drift whenever `promoted_count == 0`, including zero-candidate `no_executable_action` runs.
- `tests/unit/test_phase7_benchmark_tool.py`
  - Added focused unit coverage for zero-candidate official mutation failure and clean zero-candidate policy success.
- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java`
  - Added `requiredStrictLongField(...)` so raw JSON integer tokens cannot be matched by prefix from fractional values.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/DetourMoveService.java`
  - Source checkpoint identity parsing now uses the strict long parser.
  - Movement-plan embedded checkpoint identity parsing proves mapped numeric `byte_count` is finite, integral, and in range before conversion.
- `tests/integration/test_rw_worker_lifecycle.py`
  - Added raw stdio negatives for fractional plan request identity, apply request identity, and embedded movement-plan identity.
- Docs updated:
  - `docs/codex/interface_inventory.md`
  - `docs/codex/repo_map.md`
  - `docs/codex/test_inventory.md`

## Verification
- `python -m pytest tests/unit/test_phase7_benchmark_tool.py -q` -> `2 passed`.
- `python -m pytest tests/integration/test_rw_worker_lifecycle.py -q` -> `5 passed, 4 subtests passed`.
- `rg -n "move\\.detour.*NOT_IMPLEMENTED|NOT_IMPLEMENTED.*move\\.detour" docs/codex/interface_inventory.md` -> no matches.
- `rg -n "promotion_gate\\.py.*P7|P7 movement candidates use the existing exact logical-hash promotion path" docs/codex/repo_map.md` -> matched the promotion-gate row.
- `python -m py_compile tools/phase7/run_recipe_portfolio_benchmark.py` -> passed.
- `python -m pytest tests/unit/test_detour_local_move.py -q` -> `14 passed, 3 subtests passed`.
- `python -m pytest tests/integration/test_controller_phase7_detour_move.py -q` -> `5 passed, 2 subtests passed`.

## Contract Notes
- P7 movement proof remains audit-only.
- P7 movement promotion still uses exact logical hash plus Vivado route/hold/pulse/timing signoff via the existing promotion gate.
- `official_output.dcp` remains lifecycle/promotion-owned only.
- No P8/P9/P10, LLM, or clockopt behavior was enabled.

## Remaining Risks
- This follow-up did not run a real Vivado/RapidWright movement apply-path benchmark.
- Existing seam 8 smoke evidence remains planner-rejection/policy-no-action evidence, not proof of a successful movement candidate.

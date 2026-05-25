# Restructure Prompt 02 - Benchmark Compatibility Adapter

## Scope completed
- Added `src/fpl26_agent/runtime/compat.py` as the temporary benchmark-facing adapter over the old controller.
- Added `src/fpl26_agent/runtime/__init__.py`.
- Updated `tools/benchmark/run_recipe_portfolio_benchmark.py` so it no longer imports `run_phase7_control_loop`, `Phase4LoopResult`, `P4_VALIDATION_NOOP`, or old action-catalog helpers directly.
- Normalized legacy controller results into phase-free `RunSummary`, `IterationRecord`, `ActionAttemptRecord`, `PromotionSummary`, and `ToolCallSummary` records.
- Sanitized old policy/catalog records at the adapter boundary so benchmark planner traces do not expose `implementation_phase`, `implementation_status`, or `scaffold_only`.
- Added `tests/unit/test_runtime_compat.py` and updated `tests/unit/test_benchmark_tool.py`.
- Updated `docs/codex/repo_map.md` and `docs/codex/test_inventory.md` for the new runtime compatibility namespace and benchmark proof coverage.

## Verification run
- `python -m py_compile src\fpl26_agent\runtime\compat.py tools\benchmark\run_recipe_portfolio_benchmark.py tests\unit\test_runtime_compat.py tests\unit\test_benchmark_tool.py` passed.
- `python -m pytest tests\unit\test_runtime_compat.py tests\unit\test_benchmark_tool.py tests\unit\test_phase6_benchmark_tool.py tests\unit\test_phase7_benchmark_tool.py -q` passed: 15 tests.
- `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run` passed for both manifest DCPs and wrote the required per-scenario files plus `artifacts/`.
- First sandboxed real-tool smoke failed during Vivado startup with `ERROR: [Common 17-356] Failed to install all user apps`; no benchmark/controller behavior was reached.
- Outside-sandbox real-tool smoke passed: `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml`.
  - Output run: `tools/benchmark/outputs/20260525T111406607872Z/`.
  - `vexriscv_re-place_2025.1`: succeeded, 1 candidate, 1 promoted, stop reason `iteration_bound`.
  - `amd_mini-isp_2025.1`: succeeded, 1 candidate, 1 promoted, stop reason `iteration_bound`.
  - Inspected artifact contract: 16 required files across 2 scenarios and 2 `artifacts/` directories.

## Open risks
- `runtime.compat` intentionally still imports the old phase-shaped controller and catalog. Later prompts should replace this adapter with final planner/action/runtime loop calls.
- The benchmark safety classifier still contains movement-specific checks because the copied benchmark has not been fully decomposed yet.
- Live docs are still phase-heavy by design until the later documentation rewrite prompt.

## Next smallest task
- Prompt 03 should add final planner interfaces beside the old policy and route benchmark planner selection through those final names without adding any LLM calls.

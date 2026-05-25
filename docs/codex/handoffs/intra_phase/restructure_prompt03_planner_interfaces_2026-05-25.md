# Restructure Prompt 03 - Planner Interfaces Without LLM

## Scope completed
- Added pure final-shaped planning interfaces under `src/fpl26_agent/planning/`:
  - `PlanningRequest`
  - `PlannedAction`
  - `PlannerDecision`
  - `ActionPlanner`
  - `NullPlanner`
  - `ScriptedPlanner`
- Updated `tools/benchmark/run_recipe_portfolio_benchmark.py` so manifest scenarios can use `planner: scripted`, `planner: null`, or `planner: current-policy`.
- Scripted planner decisions are recorded in `planner_trace.jsonl` and used as a compatibility action filter for the old controller path.
- Null planner decisions stop before launching Vivado/RapidWright while still writing the full per-scenario artifact contract.
- Updated `tools/benchmark/benchmark_manifest.example.yaml` to include a scripted `physopt.runtime` smoke and a null-planner no-action scenario.
- Added `tests/unit/test_planning.py` and updated benchmark tests for scripted/null planner traces and invalid manifest action shapes.
- Updated `tools/benchmark/README.md`, `docs/codex/repo_map.md`, and `docs/codex/test_inventory.md`.

## Verification run
- `python -m py_compile src\fpl26_agent\planning\__init__.py src\fpl26_agent\planning\base.py src\fpl26_agent\planning\null.py src\fpl26_agent\planning\scripted.py tools\benchmark\run_recipe_portfolio_benchmark.py src\fpl26_agent\runtime\compat.py tests\unit\test_planning.py tests\unit\test_benchmark_tool.py tests\unit\test_runtime_compat.py` passed.
- `python -m pytest tests\unit\test_planning.py tests\unit\test_benchmark_tool.py tests\unit\test_runtime_compat.py tests\unit\test_phase6_benchmark_tool.py tests\unit\test_phase7_benchmark_tool.py -q` passed: 21 tests.
- `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run` passed.
  - Output run: `tools/benchmark/outputs/20260525T113111728729Z/`.
  - Wrote 32 required per-scenario files across 4 scenario outputs plus 4 `artifacts/` directories.
- Outside-sandbox real-tool smoke passed: `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml`.
  - Output run: `tools/benchmark/outputs/20260525T113122761961Z/`.
  - `vexriscv_re-place_2025.1` scripted `physopt.runtime`: succeeded, 1 candidate, 1 promoted, stop reason `iteration_bound`.
  - `amd_mini-isp_2025.1` scripted `physopt.runtime`: succeeded, 1 candidate, 1 promoted, stop reason `iteration_bound`.
  - Both null-planner scenarios stopped before tool execution with zero Vivado/RW calls.
  - Inspected artifact contract: 32 required files across 4 scenario outputs and 4 `artifacts/` directories.

## Open risks
- Scripted action params are preserved in planner traces but are not yet execution params; the old controller still executes through catalog presets. This is intentional until action registry/runtime loop prompts land.
- `current-policy` remains a compatibility delegation to the old deterministic controller path, not a final planner implementation.
- No LLM client, prompt templates, OpenRouter calls, or network configuration were added.

## Next smallest task
- Prompt 04 should add the final action registry beside the old catalog and update benchmark scenario definitions to source action IDs/specs from that registry.

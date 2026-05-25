# Restructure Prompt 07 - Phase-Free Tool State API

## Scope Completed
- Added `src/fpl26_agent/runtime/tool_state.py`.
- Added final-shaped `DesignEngine`, `DesignLoadState`, `ActionToolContract`, `ToolStateSnapshot`, and `ToolStateTracker` names.
- Kept `CheckpointLifecycle` as the behavior core and wrapped it rather than changing reload/promotion semantics.
- Neutralized generic lifecycle error wording that referred to old development phases.
- Added phase-free action-contract aliases/properties to `src/fpl26_agent/actions/base.py`.
- Added benchmark `tool_state_evidence` to per-scenario JSON and Markdown summaries, including reload counts from benchmark tool-call counters and promote counts from normalized runtime results.
- Added focused tool-state unit coverage while retaining existing lifecycle behavior tests.

## Files Changed
- `src/fpl26_agent/runtime/tool_state.py`
- `src/fpl26_agent/runtime/__init__.py`
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/actions/base.py`
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
- `tests/unit/test_tool_state.py`
- `tests/unit/test_checkpoint_lifecycle.py`
- `tests/unit/test_benchmark_tool.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile src\fpl26_agent\runtime\tool_state.py src\fpl26_agent\runtime\__init__.py src\fpl26_agent\validation\checkpoint_lifecycle.py src\fpl26_agent\controller.py src\fpl26_agent\actions\base.py tools\benchmark\run_recipe_portfolio_benchmark.py tests\unit\test_tool_state.py tests\unit\test_benchmark_tool.py`
- `python -m pytest tests\unit\test_tool_state.py tests\unit\test_checkpoint_lifecycle.py -q` -> `20 passed`
- `python -m pytest tests\unit\test_benchmark_tool.py -q` -> `5 passed`
- `python -m pytest tests\unit\test_promotion_gate.py tests\unit\test_measurement.py tests\unit\test_runtime_context.py tests\unit\test_runtime_results.py tests\unit\test_runtime_compat.py tests\unit\test_planning.py tests\unit\test_action_registry.py tests\unit\test_benchmark_tool.py tests\unit\test_tool_state.py tests\unit\test_checkpoint_lifecycle.py -q` -> `80 passed, 3 subtests passed`
- Dry benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run` -> passed, run `20260525T121807198108Z`, all required per-scenario files present and summaries include tool-state evidence.
- Outside-sandbox real benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T121843314611Z`, 1 candidate, 1 promoted.
- Outside-sandbox real benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --filter amd_mini-isp_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T122036413677Z`, 1 candidate, 1 promoted.

## External Tool Notes
- Real benchmark runs were executed outside the sandbox so Vivado could start.

## Open Risks
- `ToolStateTracker` is a facade over `CheckpointLifecycle`; the old controller still uses `CheckpointLifecycle` directly. Later runtime-loop seams should consume `ToolStateTracker` directly and then expose actual before/after/final state snapshots to the benchmark.
- Benchmark tool-state evidence currently reports unavailable state snapshots because the legacy controller adapter does not emit them yet. Reload/promote evidence is real and comes from existing counters/results.

## Next Smallest Task
- Prompt 08 should introduce the new runtime-loop skeleton with measure-only/null/scripted physopt paths and start consuming the phase-free runtime context, planner, registry, and tool-state APIs.

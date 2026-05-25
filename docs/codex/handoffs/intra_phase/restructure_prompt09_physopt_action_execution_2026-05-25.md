# Restructure Prompt 09 - Physopt Action Execution

## Scope Completed
- Added final-shaped action execution types to `src/fpl26_agent/actions/base.py`: `PreparedAction`, `ActionExecutionRequest`, `ActionExecutionResult`, and `Action`.
- Implemented executable `PhysOptAction` wrappers in `src/fpl26_agent/actions/physopt.py` for `physopt.runtime` and `physopt.explore`.
- `PhysOptAction.prepare(...)` validates planner params against the `ActionSpec`, merges empty smoke params with legacy catalog preset defaults, computes a stable attempt key from effective params, and records action metadata.
- `PhysOptAction.execute(...)` delegates to the existing `PhysoptPortfolioRecipe` with the current recipe request shape and returns an `ActionExecutionResult`.
- Updated `ActionRegistry` so `get_spec(...)` returns metadata and `get_action(...)` returns executable action objects for physopt actions. Existing non-physopt legacy entries remain metadata-only and unsupported by the new runtime loop.
- Updated `runtime.loop.run_optimizer_loop(...)` to call `registry.get_action(...)`, `action.prepare(...)`, and `action.execute(...)` instead of hardcoding physopt recipe/catalog dispatch. Promotion, rollback, candidate persistence, and tool-state ownership remain in the loop/promotion gate.
- Runtime-loop planner traces now include `action_prepared` and `action_execution` records.
- Added a benchmark CLI `--planner` override for non-manifest scenarios so the runtime-loop smoke can run explicitly with `planner=scripted`.

## Files Changed
- `src/fpl26_agent/actions/base.py`
- `src/fpl26_agent/actions/physopt.py`
- `src/fpl26_agent/actions/registry.py`
- `src/fpl26_agent/actions/__init__.py`
- `src/fpl26_agent/runtime/loop.py`
- `tests/unit/test_physopt_action.py`
- `tests/unit/test_action_registry.py`
- `tests/unit/test_runtime_loop_fake.py`
- `tests/unit/test_benchmark_tool.py`
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile tools\benchmark\run_recipe_portfolio_benchmark.py tests\unit\test_benchmark_tool.py src\fpl26_agent\actions\base.py src\fpl26_agent\actions\physopt.py src\fpl26_agent\actions\registry.py src\fpl26_agent\runtime\loop.py tests\unit\test_physopt_action.py tests\unit\test_runtime_loop_fake.py tests\unit\test_action_registry.py`
- `python -m pytest tests\unit\test_physopt_action.py tests\unit\test_runtime_loop_fake.py tests\unit\test_action_registry.py tests\unit\test_benchmark_tool.py tests\unit\test_planning.py tests\unit\test_tool_state.py tests\unit\test_measurement.py -q` -> `39 passed`
- Dry benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --dry-run --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T132421941918Z`.
- Outside-sandbox real runtime-loop benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T132436044137Z`, 1 candidate, 1 promoted.
- Outside-sandbox real runtime-loop benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter amd_mini-isp_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T132607013386Z`, 1 candidate, 1 promoted.
- Planner traces for both real runs contain `planner=scripted`, `action_prepared`, `action_execution`, normalized `physopt_mode`, stable attempt key, and recipe evidence from the action object.
- DCP cleanup checks found no `.dcp` files under the output or `_work` scratch trees for both real runs above with default retention.

## External Tool Notes
- Real benchmark runs were executed outside the sandbox so Vivado could start.

## Open Risks
- Only physopt actions are executable through `ActionRegistry.get_action(...)` today. RapidWright custom recipes remain metadata-only and must continue through compatibility/controller paths until their action objects are introduced.
- `runtime.loop` still owns promotion-gate request construction and failed-action rollback. That is intentional for this seam: action objects generate candidates; the loop/gate decides whether candidates become durable.

## Next Smallest Task
- Continue migrating remaining simple action families into action objects, or proceed to the planned phase-runtime scaffolding cleanup once the supported runtime-loop surface is sufficient.

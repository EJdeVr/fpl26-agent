# Restructure Prompt 08 - Runtime Loop Skeleton

## Scope Completed
- Added `src/fpl26_agent/runtime/loop.py` with `run_optimizer_loop(...)`.
- Kept the old controller and `runtime.compat` path available.
- Added a narrow final-shaped runtime loop path for measure-only/null-planner stop and scripted `physopt.runtime`.
- The loop uses `RunContext`, `measure_current_best(...)`, `ActionRegistry`, `ActionPlanner`, `ToolStateTracker`, `CandidateStore`, `RegressionLog`, and the existing promotion gate.
- Unsupported actions fail before tool mutation.
- Added benchmark `runtime: loop` routing beside `runtime: compat`.
- Added runtime-loop physopt and null-planner smoke scenarios to `tools/benchmark/benchmark_manifest.example.yaml`.
- Added benchmark DCP retention controls. The default is now no DCP retention: per-scenario `official_output.dcp`, scratch DCPs, lifecycle working-best DCPs, and preserved candidate DCPs are deleted after identity/artifact recording. `--save-output-dcp` and `--save-scratch-dcps` opt back in; manifest booleans are `run.save_output_dcp` and `run.save_scratch_dcps`.

## Files Changed
- `src/fpl26_agent/runtime/loop.py`
- `src/fpl26_agent/runtime/__init__.py`
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
- `tools/benchmark/benchmark_manifest.example.yaml`
- `tests/unit/test_runtime_loop_fake.py`
- `tests/unit/test_benchmark_tool.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile src\fpl26_agent\runtime\loop.py src\fpl26_agent\runtime\__init__.py tools\benchmark\run_recipe_portfolio_benchmark.py tests\unit\test_runtime_loop_fake.py tests\unit\test_benchmark_tool.py`
- `python -m pytest tests\unit\test_runtime_loop_fake.py tests\unit\test_benchmark_tool.py -q` -> `12 passed`
- `python -m pytest tests\unit\test_action_registry.py tests\unit\test_planning.py tests\unit\test_tool_state.py tests\unit\test_measurement.py -q` -> `19 passed`
- Dry benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run` -> passed, run `20260525T130250033084Z`.
- Outside-sandbox real runtime-loop benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T130308357444Z`, 1 candidate, 1 promoted.
- Outside-sandbox real runtime-loop benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --filter amd_mini-isp_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T130451661253Z`, 1 candidate, 1 promoted.
- Outside-sandbox compatibility benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime compat --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T130643176610Z`, 1 candidate, 1 promoted.
- DCP cleanup checks found no `.dcp` files under the output or `_work` scratch trees for the real runs above when default retention was used.

## External Tool Notes
- Real benchmark runs were executed outside the sandbox so Vivado could start.

## Open Risks
- `runtime.loop` still has a narrow physopt execution helper that delegates to the existing recipe. Prompt 09 should move this execution ownership fully into `actions/physopt.py`.
- RapidWright custom actions remain unsupported by the new runtime loop. They should continue to run through compatibility/controller paths until their action objects are introduced.
- The benchmark still prints `official_output` paths even when the DCP bundle has been deleted; the final identity remains recorded in JSON before cleanup.

## Next Smallest Task
- Prompt 09 should add final-shaped action execution objects and move physopt prepare/execute/retry-key ownership out of `runtime.loop`.

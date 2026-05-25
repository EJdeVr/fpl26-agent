# Restructure Prompt 10 - Remove Phase Runtime Scaffolding

## Scope Completed
- Removed production phase control-loop APIs from `src/fpl26_agent/controller.py`; the module now owns session factories plus `run_baseline_harness(...)` only.
- Routed benchmark compatibility execution through `runtime.compat` -> `runtime.loop.run_optimizer_loop(...)` instead of old phase wrappers.
- Reduced `policy/action_catalog.py` to phase-free preset metadata and deleted the old deterministic phase admission/ranking modules.
- Renamed generic recipe/equivalence certificate constants away from P5/P6 wording where they are part of shared production APIs.
- Kept RapidWright custom recipe internals private and unchanged except for necessary compatibility updates; remaining P6/P7 strings are isolated to those recipe families.
- Updated tests so permanent runtime behavior is covered by runtime/action/planner/tool-state/measurement/promotion/equivalence/worker/benchmark tests instead of phase-wrapper source-shape tests.

## Files Changed
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/runtime/compat.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/action_ranker.py` (deleted)
- `src/fpl26_agent/policy/rules.py` (deleted)
- `src/fpl26_agent/actions/registry.py`
- `src/fpl26_agent/recipes/base.py`
- `src/fpl26_agent/recipes/physopt_portfolio.py`
- `src/fpl26_agent/recipes/selective_reroute.py`
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/validation/recipe_certificates.py`
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
- `tools/benchmark/README.md`
- `tools/benchmark/benchmark_manifest.example.yaml`
- focused unit/integration tests under `tests/`
- repo-memory updates in `docs/codex/repo_map.md`, `docs/codex/interface_inventory.md`, and `docs/codex/test_inventory.md`

## Retired Tests
The following tests were deleted because they only protected historical phase/scaffold/source-shape behavior:
- `tests/unit/test_policy_actions.py`
- `tests/unit/test_controller_phase7.py`
- `tests/unit/test_phase4_benchmark_tool.py`
- `tests/unit/test_phase5_benchmark_tool.py`
- `tests/unit/test_phase6_benchmark_tool.py`
- `tests/unit/test_phase7_benchmark_tool.py`
- `tests/integration/test_controller_phase5_physopt.py`
- `tests/integration/test_controller_phase6_replication.py`
- `tests/integration/test_controller_phase7_detour_move.py`

Permanent behavior from those areas is now covered by runtime loop, physopt action, action registry, planner, tool-state, promotion/equivalence, worker protocol, baseline harness, and benchmark artifact tests.

## Verification
- `python -m compileall -q src\fpl26_agent`
- Focused runtime/action/planner/tool-state/measurement/promotion/benchmark tests -> `80 passed, 3 subtests passed`
- `python -m pytest tests\integration\test_controller_baseline.py -q` -> `1 passed`
- `python -m pytest tests\unit -q` -> `584 passed, 168 subtests passed`
- `python -m pytest tests\integration -q` -> `25 passed, 10 skipped, 19 subtests passed`
- `python -m compileall -q src\fpl26_agent tools\benchmark tests`
- Dry benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --dry-run --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T135358278519Z`
- Outside-sandbox real benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T135415419404Z`, one candidate promoted.
- Outside-sandbox real benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter amd_mini-isp_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T135544654338Z`, one candidate promoted.
- Post-run DCP checks found no retained `.dcp` files under the real benchmark run folders.
- Source grep for `run_phase`, `Phase4LoopResult`, `current_phase`, `P4_VALIDATION_NOOP`, `ImplementationStatus`, `implementation_phase`, `scaffold_only`, and `unsupported_p55` returned no production-source hits.

## External Tool Notes
- Real benchmarks were executed outside the sandbox every time so Vivado and RapidWright could start.

## Open Risks
- Production runtime support is intentionally narrow after this cleanup: `runtime.loop` supports measure-only/null-planner flow and executable physopt actions. RapidWright custom recipes still need future action-object wrappers before they are runtime-loop executable again.
- Remaining P6/P7 names are private to clustered replication and detour movement recipe internals and were intentionally not deeply rewritten in this seam.

## Next Smallest Task
- Continue with the live documentation cleanup seam so root/live docs describe the final runtime loop, planner, action registry, benchmark, and testing policy without presenting phase scaffolding as current architecture.

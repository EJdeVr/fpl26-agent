# Restructure Prompt 04 - Action Registry Beside Old Catalog

## Scope Completed
- Added `src/fpl26_agent/actions/` as a phase-free metadata surface beside the old deterministic catalog.
- Added `ActionSpec`, `ActionToolContract`, `ActionParameterSchema`, `ActionRegistry`, and `build_default_action_registry(...)`.
- Added first-class metadata for `physopt.runtime` and `physopt.explore`, including Vivado-only tool contracts, recipe-certificate equivalence mode, preset-derived runtime estimates, and JSON-schema-like params validation.
- Added metadata-only wrappers for existing non-noop legacy catalog entries so benchmark manifests can validate known action IDs without exposing phase/scaffold fields.
- Wired `tools/benchmark/run_recipe_portfolio_benchmark.py` to validate manifest/scenario action IDs and scripted params through `ActionRegistry` before Vivado/RapidWright startup.
- Added compact selected action-spec summaries to benchmark planner traces and scenario records.
- Added registry tests and extended benchmark dry-run tests for registry validation failure artifacts.

## Files Changed
- `src/fpl26_agent/actions/__init__.py`
- `src/fpl26_agent/actions/base.py`
- `src/fpl26_agent/actions/physopt.py`
- `src/fpl26_agent/actions/registry.py`
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
- `tests/unit/test_action_registry.py`
- `tests/unit/test_benchmark_tool.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile src\fpl26_agent\actions\base.py src\fpl26_agent\actions\physopt.py src\fpl26_agent\actions\registry.py src\fpl26_agent\actions\__init__.py tools\benchmark\run_recipe_portfolio_benchmark.py tests\unit\test_action_registry.py tests\unit\test_benchmark_tool.py`
- `python -m pytest tests\unit\test_action_registry.py -q` -> `7 passed`
- `python -m pytest tests\unit\test_planning.py -q` -> `5 passed`
- `python -m pytest tests\unit\test_benchmark_tool.py -q` -> `5 passed`
- `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run` -> passed, run `20260525T114315344422Z`, all required per-scenario files present.
- Outside-sandbox real benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml` -> passed, run `20260525T114523122629Z`.
  - `vexriscv_re-place_2025.1 / physopt_runtime_smoke`: succeeded, 1 candidate, 1 promoted.
  - `amd_mini-isp_2025.1 / physopt_runtime_smoke`: succeeded, 1 candidate, 1 promoted.
  - Both null-planner `no_action` scenarios succeeded without tool startup.
  - All required per-scenario benchmark files were present.

## External Tool Notes
- Real benchmark runs must be executed outside the sandbox. A sandboxed Vivado attempt failed before checkpoint work with `Failed to install all user apps` / `load_features`; the outside-sandbox rerun passed.

## Open Risks
- `ActionRegistry` is metadata-only in this seam. Execution still flows through `runtime.compat` and the old controller/catalog path.
- Non-physopt action specs are intentionally permissive metadata wrappers until later prompts move execution and param ownership into action objects.

## Next Smallest Task
- Prompt 05 should extract current-best measurement into a phase-free runtime module while keeping controller behavior unchanged and keeping the benchmark as the proof gate.

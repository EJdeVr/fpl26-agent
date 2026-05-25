# Benchmark Run-Folder Aggregate Outputs

## Scope Completed
- Changed the default aggregate benchmark output paths so `control_loop_benchmark.json` and `control_loop_benchmark.md` are written inside the timestamped run directory.
- Preserved explicit `--records` and `--summary` overrides for callers that intentionally choose custom paths.
- Updated the benchmark README to document the single-run-folder layout.
- Extended benchmark-tool unit coverage so dry runs fail if default aggregate files are written directly under the parent output directory.

## Files Changed
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
- `tools/benchmark/README.md`
- `tests/unit/test_benchmark_tool.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile tools\benchmark\run_recipe_portfolio_benchmark.py tests\unit\test_benchmark_tool.py`
- `python -m pytest tests\unit\test_benchmark_tool.py -q` -> `8 passed`
- Outside-sandbox real runtime-loop benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1` -> passed, run `20260525T133153772422Z`, 1 candidate, 1 promoted.
- The real run wrote:
  - `tools/benchmark/outputs/20260525T133153772422Z/control_loop_benchmark.json`
  - `tools/benchmark/outputs/20260525T133153772422Z/control_loop_benchmark.md`
  - per-scenario artifacts under the same timestamped directory.
- A post-run check found no default aggregate files directly under `tools/benchmark/outputs/` and no retained `.dcp` files under the real run folder.

## External Tool Notes
- The real benchmark was executed outside the sandbox so Vivado and RapidWright could start.

## Open Risks
- Older benchmark runs still have their historical parent-level aggregate files on disk. This change affects new default runs only and does not migrate old ignored output artifacts.

## Next Smallest Task
- Continue the restructuring migration with the next action/runtime cleanup seam, keeping the benchmark output contract in this single-run-folder shape.

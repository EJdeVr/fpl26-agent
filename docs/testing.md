# Testing

Tests live under `tests/unit`, `tests/integration`, and `tests/golden`.

Use focused tests for the boundary you changed, then run the broader suites before a restructuring checkpoint.

## Standard Commands

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit tests\golden -q
python -m pytest tests\integration -q
```

Benchmark smoke:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --dry-run
```

Planner-boundary dry smoke:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction,physopt_runtime_most_critical --max-dcps 1 --dry-run
```

Real benchmark smoke, outside restrictive sandboxes:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter amd_mini-isp_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1
```

## Permanent Behavior To Protect

Rewrite or keep tests that protect:

- runtime loop behavior
- action registry metadata and parameter validation
- executable action preparation/execution
- planner validation and traces
- measurement and feature snapshot assembly
- checkpoint and tool-state transitions
- promotion, rejection, and rollback
- equivalence checks and certificates
- config and resource parsing
- Vivado and RapidWright protocols
- benchmark artifact contracts
- schema/golden compatibility
- compact feature-view compatibility

## Tests That Can Be Retired

Delete tests when they only preserve removed development shape, such as:

- old wrapper names
- source-string assertions for removed wording
- historical benchmark names as current truth
- removed implementation-status fields
- removed validation no-action placeholders
- current-work claims that now live only in `docs/legacy_development`

Do not delete tests merely because they are difficult. If a test protects permanent behavior, update it to the final runtime/planner/action shape.

## Skips

Do not broad-skip failures to get a green run.

Real-tool tests may skip when required tools or DCPs are absent. Existing real-tool gates use environment variables such as `FPL26_REAL_DCP` and recipe-specific opt-in variables. A skipped real-tool test is not proof that the real-tool path works.

## Real-Tool Evidence

When Vivado, Java/RapidWright, and public benchmark DCPs are available, prove at least:

- dry benchmark artifact contract
- one scripted `physopt.runtime` runtime-loop smoke on `vexriscv_re-place_2025.1`
- one scripted `physopt.runtime` runtime-loop smoke on `amd_mini-isp_2025.1`
- one feature-only general benchmark smoke when validating feature extraction/measurement docs
- one planner-boundary manifest smoke when validating controller-boundary docs

Each real smoke should inspect the scenario output for required JSON/Markdown artifacts and for planner/action/promotion evidence.

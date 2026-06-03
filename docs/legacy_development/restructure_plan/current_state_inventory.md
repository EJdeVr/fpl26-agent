# Phase 0 Current State Inventory

Generated: 2026-05-28

Baseline:

- Branch: `main`
- Commit: `90e7d766165d952d5a73c91ffe6b82357dc60e98`
- Working tree before this Phase 0 docs update: clean

Scope: Phase 0 only. This inventory records current behavior and callers before any production-code restructure. No production code was changed.

## Context Used

Read:

- `AGENTS.md`
- `docs/restructure_plan/implementation_plan.md`
- `docs/restructure_plan/context.md`

Relevant context for Phase 0:

- The restructure is a boundary cleanup, not an algorithm rewrite.
- Preserve current path-group creation semantics, Vivado/RapidWright evidence semantics, physopt behavior, `ActionRegistry` authority, promotion-gate authority, checkpoint lifecycle ownership, contest-clock Fmax calculation, and benchmark production-control-flow coverage.
- `features/extraction.py` currently owns live Vivado/RapidWright evidence orchestration, feature-stage sequencing, path-group stage sequencing, snapshot construction, artifact assembly, bundle validation, final feature matrix construction, and runtime measurement support.
- `runtime.loop.run_optimizer_loop(...)` currently owns action execution, candidate recording, promotion/rejection, rollback, and remeasurement.
- `runtime.measurement.measure_current_best(...)` currently calls full feature extraction.
- Future `FeatureProvider`, `MeasurementProvider`, planner boundary modules, cache layers, diagnostics policy, Java splitting, artifact movement, LLM schemas, and compatibility-wrapper removal are out of scope for Phase 0.

No external internet sources were used for this inventory.

## Entry Point Caller Inventory

### `extract_feature_evidence(...)`

Definition:

- `src/fpl26_agent/features/extraction.py:705`

Direct production caller:

- `src/fpl26_agent/runtime/measurement.py:84`
  - `measure_current_best(...)` builds `FeatureEvidenceExtractionConfig` and calls `extract_feature_evidence(...)`.

Developer and benchmark callers:

- `tools/feature_extraction/feature_extraction_benchmark.py:2459`
  - Direct feature extraction benchmark path.

Public re-export:

- `src/fpl26_agent/features/__init__.py`

Important tests:

- `tests/unit/test_measurement.py`
  - Patches `fpl26_agent.runtime.measurement.extract_feature_evidence` and verifies measurement ordering.
- `tests/unit/test_feature_snapshot_pipeline.py`
  - Inspects and exercises feature snapshot/final matrix behavior.
- `tests/unit/test_main.py`
  - Uses `fake_extract_feature_evidence(...)` for controller/main behavior.

### `measure_current_best(...)`

Definition:

- `src/fpl26_agent/runtime/measurement.py:38`

Direct production and runtime callers:

- `src/fpl26_agent/runtime/loop.py:20`
  - Imports `measure_current_best`.
- `src/fpl26_agent/runtime/loop.py:59`
  - Uses it as the default `measure_fn`.
- `src/fpl26_agent/runtime/loop.py:458`
  - `_measure(...)` invokes the selected `measure_fn`.
- `src/fpl26_agent/controller.py:97`
  - Baseline harness path calls `measure_current_best(...)` directly.

Developer and benchmark callers:

- `tools/feature_extraction/feature_extraction_benchmark.py:2421`
- `tools/feature_extraction/feature_extraction_benchmark.py:4949`

Public re-export:

- `src/fpl26_agent/runtime/__init__.py`

Important tests:

- `tests/unit/test_measurement.py`
- `tests/unit/test_runtime_loop_fake.py`

### `final_feature_matrix_from_snapshot(...)`

Definition:

- `src/fpl26_agent/features/extraction.py:668`

Direct production caller:

- `src/fpl26_agent/features/extraction.py:1070`
  - `extract_feature_evidence(...)` writes `contracts.FINAL_FEATURE_MATRIX_ARTIFACT` using `final_feature_matrix_from_snapshot(feature_snapshot)`.

Important tests:

- `tests/unit/test_feature_snapshot_pipeline.py:264`
- `tests/unit/test_feature_snapshot_pipeline.py:435`

### `build_llm_feature_matrix(...)` and Projection Helpers

Definition:

- `src/fpl26_agent/features/llm_matrix.py:100`

Current behavior:

- Builds the compact planner-facing matrix shape with:
  - `global_context`
  - `candidate_path_group_snapshot`
- Uses schema versions:
  - `llm_physopt_global_context_v3`
  - `llm_physopt_candidate_path_group_snapshot_v3`

Direct production use:

- No direct production caller found in the targeted search.
- The production final-matrix artifact path currently goes through `final_feature_matrix_from_snapshot(...)`, which produces the same compact shape from lower-level LLM projection helpers.

Public re-export:

- `src/fpl26_agent/features/__init__.py`

Important tests:

- `tests/unit/test_feature_snapshot_pipeline.py:475`
  - Compares `final_feature_matrix_from_snapshot(snapshot)` output against `build_llm_feature_matrix(snapshot)`.

## Current Measurement Data Flow

Current runtime path:

```text
run_optimizer_loop(...)
  -> _measure(...)
  -> measure_current_best(...)
  -> extract_feature_evidence(...)
  -> EvidenceFeatureSnapshot / artifacts / operation_log
  -> CurrentMeasurement
```

Current baseline harness path:

```text
controller baseline harness
  -> measure_current_best(...)
```

Observed behavior in `src/fpl26_agent/runtime/measurement.py`:

- Validates requested `path_count` before querying tools.
- Builds `FeatureEvidenceExtractionConfig`.
- Calls `extract_feature_evidence(...)`.
- Derives contest-clock metrics and critical paths from the feature extraction result/snapshot.
- Runs `vivado_session.run_fast_gate(...)`.
- Returns `CurrentMeasurement` containing checkpoint identity, benchmark id, contest clock, metrics, critical paths, fast-gate result, feature snapshot, worker feature metadata, and the full feature extraction result.

Observed behavior in `src/fpl26_agent/runtime/loop.py`:

- `MEASURE_ONLY = "measure_only"`.
- `max_iterations == 0` records a measurement and stops with `measure_only`.
- Normal loop behavior builds a `PlanningRequest` that can still carry the full feature snapshot, validates actions through `ActionRegistry`, executes candidate actions, applies promotion/rejection, rolls back when needed, and remeasures after attempts.

## Current Final Matrix Data Flow

Current production artifact path:

```text
extract_feature_evidence(...)
  -> EvidenceFeatureSnapshot
  -> final_feature_matrix_from_snapshot(feature_snapshot)
  -> artifacts[contracts.FINAL_FEATURE_MATRIX_ARTIFACT]
```

The final matrix is still derived from the full evidence snapshot. Later prompts are expected to split view construction, but Phase 0 leaves this behavior unchanged.

## Benchmark Scenario Behavior

Relevant current benchmark contracts:

- `tools/benchmark/manifest.py` normalizes `feature_extraction` to runtime loop, planner null, no action id, and zero iterations.
- `tools/benchmark/runner.py` enforces zero iterations for `feature_extraction`.
- Non-feature scenarios such as `physopt.runtime` use the selected planner/runtime/action scenario path.

## Tests Run

Focused baseline tests:

```powershell
python -m pytest tests\unit\test_measurement.py tests\unit\test_feature_snapshot_pipeline.py tests\golden\test_feature_snapshot_schema.py tests\golden\test_feature_snapshot_determinism.py tests\unit\test_runtime_loop_fake.py tests\unit\test_benchmark_manifest.py tests\unit\test_benchmark_runner.py tests\unit\test_benchmark_runtime_bridge.py -q
```

Result:

- `42 passed in 2.00s`

Additional physopt/equivalence focused tests:

```powershell
python -m pytest tests\unit\test_physopt_portfolio.py tests\unit\test_equivalence.py -q
```

Result:

- `49 passed in 1.75s`

## Benchmarks Run

### Dry Run: Scenario Parsing and Artifact Writing

Command:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"; python tools\benchmark\run_recipe_portfolio_benchmark.py --dry-run --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker never --scenarios feature_extraction,physopt.runtime --runtime loop --planner scripted --output-dir "tools\benchmark\outputs\restructure_phase0_dry_run_$stamp" --work-dir "tools\benchmark\_work\restructure_phase0_dry_run_$stamp"
```

Output root:

- `tools\benchmark\outputs\restructure_phase0_dry_run_20260528T183837\20260528T163838957369Z`

Inspected:

- `control_loop_benchmark.json`
- `control_loop_benchmark.md`
- per-scenario `summary.json`
- per-scenario `summary.md`
- per-scenario timeline files

Result:

- `feature_extraction`: succeeded, stop reason `dry_run`, candidates `0`, promoted `0`, Vivado opens `0`, RapidWright reloads `0`, warning `dry_run_no_fpga_tools_executed`.
- `physopt.runtime`: succeeded, stop reason `dry_run`, candidates `0`, promoted `0`, Vivado opens `0`, RapidWright reloads `0`, warning `dry_run_no_fpga_tools_executed`.

Note: the prompt's sample command included `--max-iterations 1`, but current benchmark code requires `feature_extraction` to run with zero iterations. The dry-run command therefore used the current manifest/runner contract.

### Real Feature-Only Benchmark

Command was requested and run outside the sandbox because it uses Vivado/RapidWright:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"; python tools\benchmark\run_recipe_portfolio_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --scenarios feature_extraction --runtime loop --planner null --output-dir "tools\benchmark\outputs\restructure_phase0_feature_only_$stamp" --work-dir "tools\benchmark\_work\restructure_phase0_feature_only_$stamp"
```

Output root:

- `tools\benchmark\outputs\restructure_phase0_feature_only_20260528T183909\20260528T163910390618Z`

Inspected:

- aggregate `control_loop_benchmark.json`
- aggregate `control_loop_benchmark.md`
- `amd_mini-isp_2025.1\feature_extraction\summary.json`
- `amd_mini-isp_2025.1\feature_extraction\summary.md`
- `amd_mini-isp_2025.1\feature_extraction\logs\timeline.md`
- `amd_mini-isp_2025.1\feature_extraction\tool_calls.json`
- `amd_mini-isp_2025.1\feature_extraction\metrics_before.json`
- `amd_mini-isp_2025.1\feature_extraction\metrics_after.json`
- `amd_mini-isp_2025.1\feature_extraction\candidates.jsonl`

Result:

- Status: succeeded
- Stop reason: `measure_only`
- Candidates: `0`
- Promoted: `0`
- Failures/warnings: none
- Vivado opens: `1`
- RapidWright reloads: `1`
- Vivado physopt calls: `0`
- Vivado save checkpoint calls: `0`
- Detour plan/apply calls: `0`
- `candidates.jsonl` was empty.
- Metrics before and after matched:
  - clock `clk_fpl26contest`
  - WNS `-1.686 ns`
  - Fmax `307.12530712530713 MHz`
- Timeline included `runtime.loop.start`, `vivado.open_checkpoint`, `rapidwright.reload_from`, `vivado.fast_gate`, `runtime.loop.end`, `baseline.summary`, and `feature_snapshot.summary`.

This proves the current benchmark `feature_extraction` scenario follows measure-only runtime-loop behavior and does not attempt physopt.

### Real `physopt.runtime` Smoke

Command was requested and run outside the sandbox because it uses Vivado/RapidWright:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"; python tools\benchmark\run_recipe_portfolio_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --scenarios physopt.runtime --runtime loop --planner scripted --max-iterations 1 --output-dir "tools\benchmark\outputs\restructure_phase0_physopt_runtime_$stamp" --work-dir "tools\benchmark\_work\restructure_phase0_physopt_runtime_$stamp"
```

Output root:

- `tools\benchmark\outputs\restructure_phase0_physopt_runtime_20260528T184046\20260528T164047758146Z`

Inspected:

- aggregate `control_loop_benchmark.json`
- aggregate `control_loop_benchmark.md`
- `amd_mini-isp_2025.1\physopt.runtime\summary.json`
- `amd_mini-isp_2025.1\physopt.runtime\summary.md`
- `amd_mini-isp_2025.1\physopt.runtime\logs\timeline.md`
- `amd_mini-isp_2025.1\physopt.runtime\tool_calls.json`
- `amd_mini-isp_2025.1\physopt.runtime\metrics_before.json`
- `amd_mini-isp_2025.1\physopt.runtime\metrics_after.json`
- candidate artifact
- recipe provenance artifact
- equivalence artifact

Result:

- Status: succeeded
- Stop reason: `iteration_bound`
- Candidates: `1`
- Promoted: `1`
- Failures/warnings: none
- Vivado opens: `1`
- RapidWright reloads: `2`
- Vivado physopt calls: `1`
- Vivado save checkpoint calls: `1`
- Detour plan/apply calls: `0`
- Action attempt: `physopt.runtime`
- Physopt command evidence: `phys_opt_design -routing_opt -path_groups {PG_AUTO_0}`
- Target candidate path group: `PG_AUTO_0`
- Candidate outcome: `PROMOTED`
- Fast gate: ok
- Equivalence required: `true`
- Equivalence mode: `RECIPE_CERTIFICATE`
- Equivalence outcome: `PASS`
- Certificate validation status: `physical_only_recipe_valid`
- Recipe provenance:
  - `recipe_name`: `physopt_portfolio`
  - `recipe_version`: `physopt-portfolio-v2`
  - `mutation_status`: `MUTATED_SCRATCH`
  - `scope_kind`: `physopt_design`
  - `scope_digest`: `recipe-scope-sha256:5b42258819141640e45a0447dd0d534dfedd1a57ff3f93c71d39638c66226265`
- Metrics:
  - before WNS `-1.686 ns`, Fmax `307.12530712530713 MHz`
  - after WNS `-1.677 ns`, Fmax `307.9765937788728 MHz`
  - candidate delta Fmax `0.8512868746928461 MHz`
  - candidate delta WNS `0.008999999999999897 ns`
- Timeline included normal runtime control events: `runtime.loop.start`, `recipe.execute.start`, `recipe.execute.end`, `candidate.saved`, `recipe.provenance.written`, `promotion_gate.equivalence`, `candidate.artifact.write`, `runtime.loop.end`, `recipe.provenance.summary`, `candidate.result`, and `equivalence.result`.

This proves the current `physopt.runtime` benchmark path exercises normal action validation/execution, candidate artifact writing, promotion, recipe provenance, and equivalence evidence.

## Notes and Blockers

- No suspicious Phase 0 benchmark behavior was observed.
- No production code, tests, benchmark code, DCP loading, path-group logic, promotion logic, or feature extraction semantics were changed.
- The only prompt deviation was the dry-run command flag adjustment documented in `docs/restructure_plan/implementation_deviations.md`.

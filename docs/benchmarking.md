# Benchmarking

The general benchmark harness is `tools/benchmark/run_recipe_portfolio_benchmark.py`.

It is the restructuring safety harness and the primary proof path for the current runtime loop. Keep it working after every cleanup seam.

The focused feature extraction smoke harness is `tools/feature_extraction/feature_extraction_benchmark.py`. It is separate from the recipe portfolio benchmark and exists to grow the new evidence-first feature extraction artifacts one producer at a time. It has no dry-run mode; it starts real Vivado and RapidWright sessions, calls the same production evidence extractor used by runtime measurement, writes the Prompt 0 feature extraction artifact filenames, emits real `vivado_critical_paths.json` timing evidence, builds `candidate_path_group_snapshot.json`, runs capped Vivado setup/hold selector validation into `selector_validation.json`, validates generated Vivado `group_path` groups into `vivado_path_group_validation.json`, adds global context, RapidWright enrichment, cross-group context, and transparent derived evidence flags, and writes bounded diagnostics such as `derived_evidence_flags_diagnostics.json` alongside the final snapshot. Candidate groups are the first K distinct Vivado timing startpoint-to-endpoint selectors from the critical setup sample; generated `group_path` Tcl uses the timing startpoint as `-from`, `first_data_source_pin` remains physical evidence only, and broad groups are reported through capped validation evidence rather than subdivided. There is no selector anchor search or `-through` path-group construction. The benchmark summary exposes RapidWright payload caps, the Java route-branch candidate evaluation window, route-geometry net-PIP/branch-walk budgets, fanout hot-net evaluation/sink-scan budgets, and full-design route-pressure cache status, including candidate, evaluated, omitted-before-evaluation, full, partial, sampled, unavailable, emitted, emit-cap omission, cache-hit, cache-miss, and computed counts. The LLM-facing subset is written separately as `final_feature_matrix.json`; the benchmark fetches the pruned global context and the pruned per-iteration candidate snapshot separately from `fpl26_agent.features.llm_matrix`, then stores both under the same `global_context`/`candidate_path_group_snapshot` JSON envelope. Use `--exercise-route-pressure-cache` for a focused production-path smoke that writes `route_pressure_cache_smoke.json` with two same-checkpoint route-pressure cache hits.

Use `--exercise-runtime-measurement` when verifying the runtime seam. It writes `runtime_measurement_summary.json` beside the normal artifacts and proves that `measure_current_best(...).feature_snapshot.to_dict()` serializes the evidence-first `global_context` plus `candidate_path_group_snapshot` bundle.

## Module Ownership

The CLI file should stay thin: parse flags, load the normalized manifest, call the runner, and return an exit code. Put new benchmark behavior in the owning module:

- `manifest.py`: manifest loading, CLI override merging, run/benchmark/scenario specs, and structural validation.
- `discovery.py`: DCP discovery, benchmark filtering, and generated-output skipping.
- `paths.py`: timestamped run directory and per-scenario path construction.
- `runner.py`: benchmark-target and scenario orchestration.
- `runtime_bridge.py`: `RunContext` construction, planner/registry wiring, and runtime invocation.
- `dry_run.py`: fake benchmark records for artifact-shape tests without tool startup.
- `artifacts.py`: per-scenario artifact files and JSON/Markdown serialization.
- `dcp_retention.py`: output and scratch DCP cleanup/retention policy.
- `tool_tracing.py`: Vivado/RapidWright call counters and `tool_calls.json` data.
- `summary.py`: aggregate `control_loop_benchmark.json` and `.md`.

When adding a flag or manifest field, update `manifest.py`, the relevant owner module, this doc, and focused tests. Do not re-grow the CLI into the orchestration layer.

## Runtime Engines

`runtime: loop`

Runs `fpl26_agent.runtime.loop.run_optimizer_loop(...)`. This is the primary path for current smoke proof.

`runtime: compat`

Routes older benchmark-style requests through `fpl26_agent.runtime.compat`, which now builds a final `RunContext` and executes the runtime loop. It is a manifest-compatibility adapter, not a production phase wrapper.

Both runtime engines use the same production runtime loop. The difference is only manifest/request compatibility.

## Planner Modes

- `scripted`: deterministic action sequence, used for smoke runs
- `null`: stop decision and artifact-shape validation
- `current-policy`: compatibility label; forced runtime-loop scenarios are translated to scripted action decisions

Use `scripted` for normal one-action smoke proof.

## Dry Run

Dry run validates manifest parsing, scenario expansion, action-registry validation, and artifact writing without launching Vivado or RapidWright.

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --dry-run
```

Dry run does not prove FPGA behavior.

## Light Real Smoke

Use one iteration on small DCPs:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter amd_mini-isp_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1
```

The directive-specific physopt scenarios are also valid CLI scenarios, for example:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.routing_opt,physopt.hold_fix --max-dcps 1 --max-iterations 1
```

For explicit path groups, use a manifest action with either `target_path_group_ids` for generated candidate groups or `vivado_path_groups` for existing Vivado path group names. Omitting both runs the directive globally.

These runs require Vivado, Java/RapidWright, and local benchmark DCPs. Run them outside restrictive sandboxes so external tools can start.

## Manifest

The example manifest is `tools/benchmark/benchmark_manifest.example.yaml`.

Important fields:

- `run.max_iterations`
- `run.output_dir`
- `run.work_dir`
- `run.compile_worker`
- `run.save_output_dcp`
- `run.save_scratch_dcps`
- `benchmarks[].filter`
- `scenarios[].runtime`
- `scenarios[].planner`
- `scenarios[].action_id`
- `scenarios[].actions`

The light convention is `vexriscv_re-place_2025.1` and `amd_mini-isp_2025.1`, one iteration, scripted `physopt.runtime` or one directive-specific physopt scenario.

## Outputs

Each invocation creates one timestamped run directory under the configured output root. Aggregate files live inside that directory:

- `control_loop_benchmark.json`
- `control_loop_benchmark.md`

Each scenario directory writes:

- `summary.json`
- `summary.md`
- `timeline.jsonl`
- `candidates.jsonl`
- `metrics_before.json`
- `metrics_after.json`
- `planner_trace.jsonl`
- `tool_calls.json`
- `artifacts/`

If a field is unavailable, the file should still exist and say why.

## DCP Retention

The benchmark deletes bulky DCP bundles by default after recording identities and evidence.

Use `--save-output-dcp` to retain each scenario's final `official_output.dcp`.

Use `--save-scratch-dcps` to retain scratch checkpoints, lifecycle working-best files, and preserved forensic candidate DCPs.

The manifest equivalents are `run.save_output_dcp` and `run.save_scratch_dcps`.

The feature extraction benchmark follows the same default cleanup policy for its case-local `official_output.dcp`. Use its `--save-output-dcp` flag to retain that checkpoint for debugging; it never deletes the original input DCP.

## What A Real Smoke Proves

A successful real scripted physopt smoke should show:

- baseline measurement ran
- planner path ran
- action-registry validation ran
- physopt action prepare/execute path ran
- promotion or rejection path ran for a candidate
- final official checkpoint evidence was written
- all required artifacts exist

Promotion is not guaranteed for every design and tool condition. If no candidate is attempted, the run must still prove clean stop behavior; promotion/rejection/rollback behavior must then be covered by unit or fake runtime-loop tests.

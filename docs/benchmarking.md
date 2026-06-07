# Benchmarking

The general benchmark harness is `tools/benchmark/run_recipe_portfolio_benchmark.py`.

It is the restructuring safety harness and the primary proof path for the current runtime loop. Keep it working after every cleanup seam.

The general benchmark `feature_extraction` scenario is the controller-compatible feature-only smoke. It requires `runtime=loop`, `planner=null`, and `max_iterations=0`; it measures the design through the same runtime loop and measurement path used by production behavior, then stops with measure-only evidence. In manifest mode it can also set `controller: planner_boundary` and feature-only `requests` so the general benchmark proves the planner-boundary feature request path without attempting a candidate.

The feature-only scenario starts real Vivado and RapidWright sessions, exports the Vivado timing-truth seed pool, recovers RapidWright branch evidence, builds resource-overlap indexed generated path groups, sequentially exact-resolves only the selected emit-through handles, and then writes global context, RapidWright enrichment, cross-group context, derived evidence flags, `final_feature_matrix.json`, and `final_feature_extraction.json`. Candidate groups come only from failing Vivado seed paths: clustered groups use finalized bounded `-from/-through/-to` commands backed by routed-resource evidence, and exact seed-boundary fallback groups use finalized `-from/-to` commands without `-through`. Discovery does not mutate Vivado timing constraints. Optional post-loop planner-boundary replay is enabled only with `--replay-boundary-requests` or `run.replay_boundary_requests: true`; when enabled, it uses the normal feature provider and hold-risk cache to prove boundary group-feature responses and overlay required hold slack into every final matrix group before artifacts are written. Every completed runtime scenario also writes `artifacts/planner_boundary_get_all_features.json`, a fresh planner-boundary replay of all current feature methods against the final official checkpoint. The benchmark summary exposes failing seed count, generated group count, current-most-critical group ID, clustered/fallback counts, branch resolution counts, sequential emit-through attempt counts, RapidWright payload caps, route-geometry/fanout/pressure budgets, and final matrix paths.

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
- `boundary`: manifest-only controller path that decodes planner-boundary request records and prepares physopt actions through `PlannerBoundaryDispatcher`, `ActionGateway`, and `ActionRegistry`
- `llm-manual`: runtime-loop LLM planner using terminal prompt/response input
- `llm-codex`: runtime-loop LLM planner using the isolated Codex CLI backend
- `current-policy`: compatibility label; forced runtime-loop scenarios are translated to scripted action decisions

Use `scripted` for normal one-action smoke proof.

Use `llm-manual` or `llm-codex` with a policy scenario so the LLM chooses the action:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner llm-manual --scenarios policy --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 1
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner llm-codex --scenarios policy --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 1
```

`llm-manual` prints the rendered prompt and waits for one strict JSON response. `llm-codex` launches Codex CLI as a restricted text backend in an empty temporary working directory; missing or timed-out Codex calls are recorded as invalid planner decisions rather than falling back to another planner.

## Feature-Only Scenario

Use the general benchmark feature-only scenario for controller/runtime measurement proof without action execution:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --dry-run
```

Without `--dry-run`, the same command starts Vivado and Java/RapidWright and must be run outside restrictive sandboxes. A successful real feature-only smoke should reach `stop_reason=measure_only`, produce zero candidates, and still record normal measurement and feature-snapshot summaries.

## Dry Run

Dry run validates manifest parsing, scenario expansion, action-registry validation, and artifact writing without launching Vivado or RapidWright.

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --dry-run
```

Dry run does not prove FPGA behavior.

## Light Real Smoke

Use one iteration on small DCPs:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.design --max-dcps 1 --max-iterations 1
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter amd_mini-isp_2025.1 --scenarios physopt.design --max-dcps 1 --max-iterations 1
```

Use manifest action params to select explicit physopt options, for example:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios physopt_design_most_critical --max-dcps 1 --max-iterations 1
```

For explicit generated path groups, use manifest action params with `target_path_group_ids`. Omitting path groups runs globally. Existing Vivado path-group names and raw Tcl are not planner-boundary execution inputs.

Use the manifest `physopt_design_most_critical` scenario for controller-boundary proof. It requests feature views from `FeatureProvider`, proposes `physopt.design` through `ActionGateway`, validates through `ActionRegistry`, and then executes through the normal runtime loop:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction,physopt_design_most_critical --max-dcps 1 --compile-worker always
```

Use `physopt_design_most_critical_target_minus_0p5` to prove the same scoped path-group action with `temporary_setup_wns_target_ns: -0.5`. The recipe applies the temporary contest-clock constraint only around `phys_opt_design`, restores the original constraint, and records global and local before/after timing in the original absolute constraint sense:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios physopt_design_most_critical_target_minus_0p5 --max-dcps 1 --max-iterations 1 --compile-worker always
```

Use the manifest `physopt_directive_explore` scenario for controller-boundary directive proof. It proposes `physopt.directive` with `Explore`, validates through `ActionGateway` and `ActionRegistry`, and executes `phys_opt_design -directive Explore` through the normal runtime loop:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios physopt_directive_explore --max-dcps 1 --max-iterations 1 --compile-worker always
```

Use `physopt_directive_explore_target_minus_0p5` to prove directive execution with the same temporary target wrapper. The Vivado directive command remains exactly `phys_opt_design -directive Explore`.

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
- `run.diagnostics_profile`
- `run.llm.debug`
- `run.llm.print_conversation`
- `run.llm.print_previous_attempts`
- `run.llm.prompt_timeout_sec`
- `run.llm.codex_cli_executable`
- `run.llm.codex_reasoning_effort`
- `run.llm.max_feature_request_rounds_per_iteration`
- `benchmarks[].filter`
- `scenarios[].runtime`
- `scenarios[].planner`
- `scenarios[].controller`
- `scenarios[].requests`
- `scenarios[].action_id`
- `scenarios[].actions`

Planner-boundary scenarios use `controller: planner_boundary`, `planner: boundary` for action scenarios, and compact request records such as `get_global_features`, `list_path_groups`, `get_most_critical_group`, `propose_physopt`, and `propose_physopt_directive`. The benchmark rejects raw Tcl, generated Tcl text, checkpoint paths, direct recipe params, and arbitrary Vivado path-group names in boundary request records.

LLM scenarios use `planner: llm-manual` or `planner: llm-codex` and must not set `controller`, `action_id`, or forced `actions`. The planner gathers compact boundary feature payloads, renders the LLM prompt, decodes the strict JSON intent, then validates final action requests through `ActionGateway` and `ActionRegistry` before the normal runtime loop executes anything.

`propose_physopt` and `propose_physopt_directive` may include `temporary_setup_wns_target_ns` between `-20.0` and `-0.01` ns. Benchmark traces and recipe provenance record the requested target, original period/WNS, temporary period, original/restored waveforms, and whether the temporary constraint was applied and restored.

When a physopt request omits `temporary_setup_wns_target_ns` and the measured contest-clock setup WNS is positive, recipes automatically use an effective temporary target of `-0.2` ns. Provenance records this as `temporary_setup_wns_target_source: auto_positive_wns_default`.

When a manifest is supplied, `--scenarios` filters manifest scenario IDs. Without a manifest, `--scenarios` keeps the ad hoc CLI scenario behavior.

The light convention is `vexriscv_re-place_2025.1` and `amd_mini-isp_2025.1`, one iteration, scripted `physopt.design`, the manifest `physopt_design_most_critical` boundary scenario, the manifest `physopt_directive_explore` directive-boundary scenario, or their `*_target_minus_0p5` temporary-target variants when proving the timing-target wrapper.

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

Planner-boundary scenarios include `controller` and compact `boundary_request_trace` evidence in `summary.json`, `summary.md`, and `planner_trace.jsonl`. The trace records decoded request class, dispatcher/gateway, FeatureProvider group provenance, ActionGateway/ActionRegistry validation, raw-Tcl rejection status, and the planned action returned to the runtime loop.

Completed runtime scenarios also include `planner_boundary_get_all_features_path` in `summary.json` and write `artifacts/planner_boundary_get_all_features.json`. This file records the exact `PlannerBoundaryResponse` envelopes for `get_global_features`, `list_path_groups`, `get_most_critical_group_features`, `get_group_features` for every emitted group, `get_overlap_summary_with_group_context`, `get_overlap_features` for every deterministic group pair, `get_runtime_scope` for the emitted groups, and a list of group-scoped `get_route_pressure_features` responses. The overlap summary includes each overlapping candidate group's route-overlap fields plus `candidate_group_wns_ns`, `candidate_group_best_slack_ns`, and `candidate_group_path_count` from existing emitted group evidence. Each route-utilization payload contains only `candidate_group_id`, `route_utilization_bbox_tiles`, `routing_pip_utilization`, and `sliding_window_pip_utilization`. Full-design route utilization is not requested or represented in this artifact because it is too heavy for large designs.

LLM benchmark runs record compact backend, prompt hash, response hash, decoded intent, feature-request round count, and boundary validation trace inside `planner_trace.jsonl`. Under the default benchmark/debug diagnostics profile, full prompt and raw response text are also written as per-call files under `artifacts/llm/`, with paths referenced from the compact planner trace. Production diagnostics keep the compact trace and omit those full text files.

LLM benchmark/debug runs also append every backend conversation turn to `artifacts/llm_conversations.jsonl` as the scenario is running. The JSONL stream contains full prompt/response text, hashes, backend, iteration, turn, decoded intent when available, and clear errors for backend or decode failures, so it remains useful if a long Codex CLI run stops early.

Use `--llm-debug` or manifest `run.llm.debug: true` to enable the LLM debug response field in the rendered schema. Use `--llm-print-conversation` or manifest `run.llm.print_conversation: true` to echo each LLM prompt and raw response to the terminal live while the benchmark is running. Use `--llm-print-previous-attempts` or manifest `run.llm.print_previous_attempts: true` to echo only the latest entry from the prompt's `Previous Attempts` section for each LLM prompt, plus the raw LLM response when it arrives. Terminal echo is intended for interactive debugging of `llm-codex` and `llm-manual`; artifact files remain the durable record.

## Diagnostics Profile

Use `--diagnostics-profile production` to verify compact production artifacts. Production keeps correctness evidence, metrics, candidate/provenance/equivalence records, compact planner/action records, and DCP cleanup evidence, but omits bulky diagnostics such as full planner traces, raw tool payloads, raw Tcl text, raw Java reports, full critical-path dumps, and per-call raw artifacts.

The default benchmark profile preserves the developer-oriented benchmark diagnostics expected by existing smoke workflows. The manifest equivalent is `run.diagnostics_profile`.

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

A successful real planner-boundary physopt smoke should additionally show group IDs sourced from `FeatureProvider` for targeted `physopt.design` requests, action preparation through `ActionGateway`, action validation through `ActionRegistry`, and candidate/provenance/equivalence or rejection evidence from the unchanged runtime and promotion-gate path. A successful real `physopt.directive` smoke should show the planned directive, exact `phys_opt_design -directive <Directive>` command provenance, global before/after timing, no path-group fields populated, and the same runtime promotion or rejection path.

A successful real LLM smoke should show `llm-manual` or `llm-codex` in the planner trace, full prompt/response artifacts when benchmark diagnostics are enabled, a decoded strict JSON intent, boundary validation through `ActionGateway`, normal registered action execution, and the unchanged promotion or rejection path.

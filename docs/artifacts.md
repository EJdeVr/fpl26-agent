# Artifacts

The optimizer records enough evidence to explain candidate decisions without keeping large DCP bundles by default.

## Checkpoint Files

`CheckpointManager` owns checkpoint file movement:

- input DCP is read-only source material
- `official_output.dcp` is the durable best checkpoint
- scratch checkpoints are candidates only
- promotion copies an accepted candidate to `official_output.dcp`
- rollback/rejection restores tool sessions to the clean best

The official output path is the contest-facing checkpoint. Runtime code must not mutate original benchmark inputs.

## Runtime Artifacts

`CandidateStore` writes append-only JSON artifacts under:

```text
<artifact_root>/runs/<benchmark_id>/<run_id>/
<artifact_root>/equivalence/<benchmark_id>/<run_id>/
```

Artifact types include:

- `*.candidate.json`
- `*.recipe_provenance.json`
- `*.replication_certificate.json`
- `*.movement_proof.json`
- `*.equivalence.json`
- `regressions.jsonl`

Artifact identifiers are restricted to letters, digits, `.`, `_`, and `-`.

## Benchmark Artifacts

The benchmark creates one timestamped run directory under `tools/benchmark/outputs` unless configured otherwise.

Aggregate files:

- `control_loop_benchmark.json`
- `control_loop_benchmark.md`

Per-scenario files:

- `summary.json`
- `summary.md`
- `timeline.jsonl`
- `candidates.jsonl`
- `metrics_before.json`
- `metrics_after.json`
- `planner_trace.jsonl`
- `tool_calls.json`
- `artifacts/`

Each per-scenario output also records DCP cleanup evidence and checkpoint identity information when available.

Planner-boundary scenarios also record compact `controller` and `boundary_request_trace` fields in `summary.json`, `summary.md`, and `planner_trace.jsonl`. These fields show decoded request classes, dispatcher/gateway handling, FeatureProvider group provenance, ActionGateway/ActionRegistry validation, raw-Tcl rejection status, and the planned action returned to the runtime loop.

Completed runtime scenarios write `artifacts/planner_boundary_get_all_features.json` and record its path as `planner_boundary_get_all_features_path` in `summary.json`. The file is a fresh replay of the current planner-boundary feature API against the final official checkpoint. It records exact response envelopes for global features, group index, most-critical group features, per-group features, overlap summary, per-pair overlap features, runtime scope, and group-local route-utilization features. The `get_route_pressure_features` section is a list with one entry per emitted candidate group; it does not include a full-design skipped block or a `by_group` wrapper. Each route-utilization response payload contains only `candidate_group_id`, `route_utilization_bbox_tiles`, `routing_pip_utilization`, and `sliding_window_pip_utilization`.

LLM benchmark scenarios include compact LLM call evidence in `planner_trace.jsonl`: backend, prompt/response hashes, decoded intent, feature-request round count, boundary request trace, duration, and prompt/response artifact references when full artifacts are enabled. The default benchmark/debug diagnostics profile writes full prompt and raw response text under `artifacts/llm/` and appends a live conversation stream to `artifacts/llm_conversations.jsonl`; production diagnostics omit those full text files.

## Feature Extraction Artifacts

The production feature extractor publishes stable artifact contracts for:

- `schema_contracts.json`
- `timing_truth_snapshot.json`
- `path_group_seed_pool_export.json`
- `path_group_branch_extraction.json`
- `path_group_overlap_index_diagnostics.json`
- `path_group_generated_specs.json`
- `path_group_emit_through_resolution.json`
- `path_group_seed_clustering_checkpoint.json`
- `candidate_path_group_snapshot.json`
- `global_context.json`
- `rapidwright_mapping_report.json`
- `rapidwright_enrichment.json`
- `cross_group_context_diagnostics.json`
- `derived_evidence_flags_diagnostics.json`
- `final_feature_matrix.json`
- `final_feature_extraction.json`

The focused feature extraction benchmark writes one case directory with these contract files under `artifacts/`. The general benchmark `feature_extraction` scenario is the controller/runtime proof path and records feature-snapshot summaries through the normal per-scenario benchmark artifacts.

`final_feature_matrix.json` is the compact planner-facing feature payload with `global_context` and the final `candidate_path_group_snapshot`, without benchmark logs, producer statuses, tool startup records, or intermediate reports. In planner-boundary feature-extraction benchmark runs with optional boundary replay enabled, final matrix groups are written only after the feature provider has overlaid cached Vivado hold slack for every emitted group. RapidWright route-branch evaluation limits and route-geometry net-PIP/branch-walk limits are visible in `rapidwright_enrichment.json`, `candidate_path_group_snapshot.json`, `final_feature_extraction.json`, and `final_feature_matrix.json` so capped or partial route evidence is not mistaken for complete evidence. The LLM-facing `get_global_features()` view is slimmer than the raw extractor `global_context`: it contains implementation state, clocking, setup/hold timing, and lazy RapidWright design-size/utilization data, while excluding previous attempts, schema metadata, benchmark IDs, global fanout, sampled critical-path distributions, and full-design route pressure. With `--exercise-runtime-measurement`, the focused harness also writes `runtime_measurement_summary.json` as an extra artifact showing runtime `feature_snapshot.to_dict()` with the evidence-first `global_context` and `candidate_path_group_snapshot` shape.

With `--exercise-physopt-integration`, the same harness writes `physopt_integration_smoke.json` and `post_physopt_feature_extraction.json`. The smoke artifact records selected `target_path_group_ids`, generated `group_path` commands, the exact scoped `phys_opt_design ... -path_groups {pg_...}` command, local/global timing report paths, `report_phys_opt`, promotion outcome, and the compact previous-attempt record that is fed into the next planning request as separate planner history.

## DCP Cleanup

Benchmark DCP retention is opt-in.

Default behavior:

- delete per-scenario `official_output.dcp` bundles after recording final identity
- delete scratch checkpoint bundles
- delete lifecycle working-best checkpoint bundles
- delete preserved forensic candidate checkpoint bundles

Retention flags:

- `--save-output-dcp`
- `--save-scratch-dcps`

Manifest equivalents:

- `run.save_output_dcp`
- `run.save_scratch_dcps`

Use retention only when debugging or preserving a candidate for manual Vivado/RapidWright inspection.

## Logs And Traces

`timeline.jsonl` records benchmark events and tool-call timing. Under the production diagnostics profile it is compact and may replace verbose event details with bounded omission summaries.

`planner_trace.jsonl` records scenario selection, planner decisions, runtime-loop iteration traces, action preparation, and action execution evidence. Under the production diagnostics profile it keeps compact action identity, validated params, candidate identity, and outcome evidence while omitting full planner decisions and full prepared/execution records.

For LLM planners, the compact planner decision trace identifies the selected backend and decoded JSON intent. If benchmark/debug diagnostics wrote full prompt/response files, their paths are referenced from the corresponding LLM call record. `artifacts/llm_conversations.jsonl` is append-only during the scenario and records a prompt row before each backend call and a response/error row after each call.

When a benchmark is launched with `--llm-print-conversation` or manifest `run.llm.print_conversation: true`, the same prompt and raw-response text is also printed to the terminal as each LLM backend call happens. With `--llm-print-previous-attempts` or manifest `run.llm.print_previous_attempts: true`, prompt-side terminal output is limited to the latest entry from each prompt's `Previous Attempts` section, and the raw LLM response is printed when it arrives. This is live debug output only; the durable conversation record remains `artifacts/llm_conversations.jsonl` when full LLM artifacts are enabled by the diagnostics profile.

`tool_calls.json` records summarized event counts. It is diagnostic evidence, not a promotion authority.

Correctness evidence is not optional debug output. Checkpoint identity, lifecycle state, contest-clock metrics, validated action params, candidate records, recipe provenance/certificates, promotion-gate results, equivalence records, and final official checkpoint identity must remain available when the corresponding action path runs.

Verbose observability evidence is different: raw Tcl text, full critical-path dumps, full branch/PIP/node records, raw Java reports, raw worker payloads, and long stdout tails remain out of production-profile artifacts unless a debug or benchmark diagnostics profile explicitly requests them. The current split is enforced by artifact contracts, compact feature views, benchmark DCP retention flags, and the run-level diagnostics policy boundary.

`ArtifactRetentionPolicy` is the production-level retention policy object. The benchmark still exposes the existing `--save-output-dcp` and `--save-scratch-dcps` controls, which map to the corresponding retention-policy fields without changing default cleanup behavior.

## What Not To Store

Do not commit generated DCPs, scratch trees, worker build output, benchmark output runs, or temporary tool work directories. Keep benchmark inputs outside the repo.

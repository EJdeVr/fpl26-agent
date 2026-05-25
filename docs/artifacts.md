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

## Feature Extraction Artifacts

The focused feature extraction benchmark writes one case directory with Prompt 0 contract files under `artifacts/`, including `global_context.json`, `candidate_path_group_snapshot.json`, diagnostics, and `final_feature_extraction.json`. With `--exercise-runtime-measurement`, it also writes `runtime_measurement_summary.json` as an extra artifact showing runtime `feature_snapshot.to_dict()` with the evidence-first `global_context` and `candidate_path_group_snapshot` shape.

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

`timeline.jsonl` records benchmark events and tool-call timing.

`planner_trace.jsonl` records scenario selection, planner decisions, runtime-loop iteration traces, action preparation, and action execution evidence.

`tool_calls.json` records summarized event counts. It is diagnostic evidence, not a promotion authority.

## What Not To Store

Do not commit generated DCPs, scratch trees, worker build output, benchmark output runs, or temporary tool work directories. Keep benchmark inputs outside the repo.

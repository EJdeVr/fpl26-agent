# Sandbox Cleanup Replay Evidence - 2026-05-21

## Scope Completed

- Cleaned the production sandbox timing evidence naming after the affected-path model and sibling reserve work.
- Removed stale production references to:
  - `physical_diff_probe_union`
  - full-design physical diff classes
  - sandbox design cache
  - bounded-ensemble decision names
  - selected-path-touched proxy evidence
  - Vivado-skeleton-as-score field names
- Kept `tools/phase6/tmp/replay_generic_sandbox.py` backward-compatible with old artifacts while making the new affected-path evidence the primary debugging surface.

## Production Evidence Shape

New production sandbox measurement rows emit:

- `sandbox_score_ps`
- `sandbox_worst_full_path_probe_delay_ps`
- `probe_coverage_summary`
- `repair_scope_audit`
- affected-path decision kinds such as `affected_path_edit_winner` and `affected_path_noop_winner`

`SandboxMeasurement` no longer emits `selected_path_touched_edit`, `sandbox_vivado_skeleton_worst_delay_ps`, `sandbox_worst_rw_path_delay_ps`, or `sandbox_worst_ensemble_delay_ps`.

## Replay Evidence Shape

Replay summaries now surface:

- score mode and timing mode
- `probe_budget` and derived probe caps when available
- per-kind generated/resolved/unresolved coverage
- sibling reserve evidence
- repair-scope audit evidence
- worst full-path probe kind/key aliases
- failed sandbox job count and rows
- `vivado_only_warning` when coverage exists and non-Vivado seeds generated no resolved full paths

Old artifacts degrade gracefully: when saved artifacts predate `probe_coverage_summary`, replay reports `probe_coverage_summary_absent_in_artifact` instead of inventing coverage.

## Replay Results

All replays were summary-only. No benchmark was run.

- VTR:
  - `tools/phase6/tmp/sandbox_replay_stage8_vtr_summary.json`
  - Source artifact still reports old `physical_diff_probe_union_worst_rw_delay`.
  - Critical-path context is non-diverse: 64 paths, 1 unique startpoint, 1 unique first branch.
  - Coverage fields are absent in the artifact, so sibling/affected-path coverage cannot be proven from it.
- LogicNets:
  - `tools/phase6/tmp/sandbox_replay_stage8_logicnets_summary.json`
  - Source artifact still reports old bounded-ensemble timing.
  - Critical-path context is more diverse than VTR: 64 paths, 8 unique startpoints, 18 unique first branches.
  - Coverage fields are absent in the artifact.
- Rosetta regressed 3D:
  - `tools/phase6/tmp/sandbox_replay_stage8_rosetta_summary.json`
  - Source artifact predates the new coverage evidence.
  - Critical-path context has 64 paths, 1 unique startpoint, 1 unique first branch, and 4 unique endpoints.
  - Coverage fields are absent in the artifact.

## Verification

- Replay compatibility:
  - `python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/sandbox_replay_stage8_vtr_summary.json`
  - `python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T153739103223Z/official_output/replicate.clustered.medium --summary-only --output tools/phase6/tmp/sandbox_replay_stage8_logicnets_summary.json`
  - `python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260519T231242401231Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/sandbox_replay_stage8_rosetta_summary.json`
- Replay syntax:
  - `python -m py_compile tools/phase6/tmp/replay_generic_sandbox.py`
- Required unit slice:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py tests/unit/test_phase6_benchmark_tool.py -q`
  - Result: `204 passed, 104 subtests passed`
- Direct Java compile:
  - `javac` over all `java/rw_worker/src/main/java/**/*.java` with the discovered RapidWright standalone JAR.
  - Result: `javac_returncode 0`

## Caveats

- Existing saved artifacts are too old to prove the new affected-path/sibling coverage. They only prove parser compatibility and the absence/presence of older evidence.
- Replay still recognizes old field names as compatibility fallbacks, but production Java no longer emits those stale score names.
- RapidWright timing remains sandbox evidence only; Vivado route/hold/pulse/timing and P6 certificate validation remain the final authority.

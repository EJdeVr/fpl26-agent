# Sandbox One-Stage Affected-Path Measurement - 2026-05-21

## Scope Completed
- Integrated the bounded affected-path resolver into the production sandbox timing score.
- Kept the one-stage sandbox runner:
  - load original DCP
  - apply candidate
  - repair
  - repair-scope audit
  - resolve bounded full-path probes
  - measure
  - discard design
- No full-design physical diff, design cache, or mandatory two-stage union was added.

## Behavioral Changes
- `SandboxRunner` now shares tactic-owned semantic affected-branch seeds from all edit plans with:
  - the single no-op job
  - every edit job
- Repair-audit seeds remain candidate-local and are still added by `SandboxWorker` after apply/repair.
- `SandboxTimingMeasurement` no longer scores legacy raw branch burden probes or downstream pseudo-probes.
- The sandbox score now comes only from resolved full-path probes emitted by `SandboxAffectedPathResolver`.
- Score mode/timing mode evidence is now:
  - `bounded_affected_path_full_probe_worst_rw_delay`
- Delta remains derived evidence from edit score minus no-op score; it is not an edit-ordering primitive.

## Evidence Added
- Replay live timing rows now include `probe_coverage_summary`.
- Replay summaries surface:
  - `probe_coverage_by_kind`
  - `selected_full_path_probe_count`
  - `timing_graph_resolved_full_path_probe_count`
  - `timing_graph_unresolved_full_path_probe_count`
- `SandboxTimingMeasurement` augments resolver coverage with timing-graph resolution counts and the worst resolved full-path key/kind/delay.

## Verification
- Replay compatibility:
  - `python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/sandbox_replay_stage6_vtr_final_summary.json`
  - `python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T153739103223Z/official_output/replicate.clustered.medium --summary-only --output tools/phase6/tmp/sandbox_replay_stage6_logicnets_final_summary.json`
- Python/unit suite:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py tests/unit/test_action_presets.py -q`
  - Result: `202 passed, 104 subtests passed`
- Direct Java compile:
  - `javac` over all `java/rw_worker/src/main/java/**/*.java` with the discovered RapidWright standalone JAR.
  - Result: `javac_returncode 0`

## Caveats
- Old saved artifacts predate this measurement mode, so replaying them proves parser compatibility but not new score behavior.
- The resolver still resolves affected seeds only through supplied critical-path skeletons; it does not yet discover sibling/cone paths outside that skeleton set.
- Sibling expansion was intentionally not added in this seam. It was added later in
  `sandbox_bounded_sibling_path_reserve_2026-05-21.md`.
- RapidWright timing remains approximate and is not signoff truth.

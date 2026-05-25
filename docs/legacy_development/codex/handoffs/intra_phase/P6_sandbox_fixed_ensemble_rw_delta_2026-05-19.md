# P6 Sandbox Fixed-Ensemble RW Delta - 2026-05-19

## Scope

Implemented the cleaned-up generic sandbox timing path:

- Sandbox timing mode is now `vivado_path_ensemble_rw_exact_delta`.
- Vivado critical paths are used only as the fixed path skeleton ensemble.
- RapidWright compares no-op versus edited/repaired copies on those skeletons.
- No Vivado baseline plus RapidWright arithmetic is used.
- No full-design RapidWright max-path query or affected-branch/corridor timing fallback is used.
- Clustered candidates now carry a direct `SandboxEditPlan` factory; production sandbox selection no longer reconstructs sandbox plans from emitted official plan JSON.

## Code Changes

- Added `CandidateSandboxPlanFactory` and wired it into `ClusteredCandidate`.
- Added `SandboxEditPlan.withCandidateId(...)` so the sandbox winner id is the same id used by the structural final consideration set.
- Reworked `ReplicationCandidateEnvelope.selectPlanJsonWithSandbox(...)` to call `candidate.buildSandboxEditPlan(...)` instead of `SandboxPlanLowering.fromPlanJson(...)`.
- Kept `SandboxPlanLowering.fromClusteredPlanFields(...)` as the current shared clustered-plan lowering helper; `fromPlanJson(...)` remains transitional/test-facing but is no longer in the production selector.
- Updated FF, LUT, short-cone, and ED candidate builders to create direct sandbox plan factories from the candidate semantics they already own.
- Replaced sandbox timing evidence names with:
  - `sandbox_timing_mode`
  - `sandbox_path_ensemble_size`
  - `noop_worst_rw_delay_ps`
  - `edit_worst_rw_delay_ps`
  - `sandbox_delta_ps`
  - fixed skeleton resolution counts and route status.
- Changed sandbox tie/inconclusive evidence so the structural leader is logged as `selected_by=structural_leader`, while still preserving paired no-op/edit timing values.
- Increased existing critical-path supply:
  - `configs/default.yaml`: `feature_extraction.critical_path_count: 96`
  - `configs/action_presets.yaml`: medium `max_paths_scanned: 96`
  - `src/fpl26_agent/recipes/clustered_replication.py`: medium cap `max_paths_scanned=96`
- Set `SandboxTimingMeasurement.MAX_SELECTED_PATHS = 96`, matching the Python/Vivado path supply.
- Added a serialized RapidWright checkpoint-import guard in `SandboxWorker`; workers still own independent `Design` instances, but `Design.readCheckpoint(...)` is no longer called concurrently on the same DCP/EDIF bundle.

## Root Cause Fixed

The first vtr run after the refactor failed with `clustered_sandbox_infrastructure_failure` even though sandbox timing completed.

Artifact:

- `tools/phase6/outputs/20260519T155616902227Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Root cause:

- `SandboxEditPlan.candidateId()` used a human-readable tactic/proof id like `ff|...`.
- The structural final consideration map was keyed by `ClusteredCandidate.candidateId()`.
- The sandbox selected an edit, but the winner id did not map back to a final consideration candidate.

Fix:

- `ClusteredCandidate.buildSandboxEditPlan(...)` now normalizes direct sandbox plans with `plan.withCandidateId(candidateId)`.

Verification artifact after fix:

- `tools/phase6/outputs/20260519T160759008792Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- `sandbox_status=ok`
- `sandbox_selected_candidate_id` matches a sandbox measurement and final candidate.
- Candidate promoted with `+0.155375 MHz`.

## Tests And Compile

Commands run:

- `python -m pytest tests/unit/test_worker_feature_source.py -q -k generic_sandbox`
  - Result: `2 passed, 121 deselected`
- `python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py -q`
  - Result: `30 passed, 11 subtests passed`
- `python -m pytest tests/unit/test_config.py tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py -q`
  - Result: `44 passed, 11 subtests passed`
- `python -m pytest tests/unit/test_config.py tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/golden/test_replication_certificate_schema.py -q`
  - Result: `272 passed, 120 subtests passed`
- Direct Java compile:
  - Command used the RapidWright jar from `fpl26_agent.config.discover_rapidwright_jar()`.
  - Result: `JAVAC_EXIT=0`.
  - Note: javac still prints the known Windows `AccessDeniedException` while closing the RapidWright jar, but compilation succeeds.

Source absence check:

- `rg -n "vivado_path_skeleton_delta|bounded_affected_net_timing_model_worst_branch|bounded_critical_corridor_timing_graph_max_path|getMaxDelayPath|SandboxPlanLowering\\.fromPlanJson\\(" java/rw_worker/src/main/java tests/unit/test_worker_feature_source.py -S`
- Result: only negative assertions in `tests/unit/test_worker_feature_source.py`; no production matches.

## Benchmarks

The first three benchmark entries below were the initial fixed-ensemble qualification with 64 requested critical paths. A later QA pass raised the current configured path supply to 96 and added the `SandboxWorker` checkpoint-import guard after a regressed rosetta run exposed intermittent concurrent `Design.readCheckpoint(...)` failures.

All benchmark commands used:

- `--scenarios replicate.clustered.medium`
- `--max-dcps 1`
- `--compile-worker always`
- `--clustered-sandbox-enabled`
- `--clustered-sandbox-worker-count 6`

### vtr_mcml_2025.1

Command:

`python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6`

Artifacts:

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260519T160759008792Z.json`
- Summary: `tools/phase6/outputs/20260519T160759008792Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T160759008792Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Outcome:

- Status: succeeded
- Promoted: 1
- Replication type: `ff_driver_fanout_replication_v1`
- Sandbox mode: `vivado_path_ensemble_rw_exact_delta`
- Worker count: 6, `bounded_thread_pool`
- Critical paths supplied: 64
- Unique selected skeletons: 1, because the top 64 Vivado records deduped to one identical skeleton
- Sandbox candidates: 5 edits, 10 paired measurements
- All measurements complete/routed
- No-op worst RW delay: `9534.300003051758 ps`
- Edit worst RW delay: `9241.999969482422 ps`
- Sandbox delta: `-292.30003356933594 ps`
- Vivado promotion: `+0.155375 MHz`, equivalence PASS

### logicnets_jscl_2025.1

Command:

`python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6`

Final evidence run artifacts:

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260519T162354379459Z.json`
- Summary: `tools/phase6/outputs/20260519T162354379459Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T162354379459Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Outcome:

- Status: succeeded
- Promoted: 1
- Replication type: `lut_cell_replication_v1`
- Sandbox mode: `vivado_path_ensemble_rw_exact_delta`
- Worker count: 6, `bounded_thread_pool`
- Critical paths supplied: 64
- Unique selected skeletons: 18
- Sandbox candidates: 4 edits, 8 paired measurements
- All measurements complete/routed
- Sandbox status: `inconclusive`
- Decision reason: `clustered_sandbox_vivado_skeleton_timing_tie`
- No-op worst RW delay: `2330.0000610351562 ps`
- Edit worst RW delay: `2330.0000610351562 ps`
- Sandbox delta: `0.0 ps`
- Logged selection: `selected_by=structural_leader`
- Vivado promotion: `+0.979493 MHz`, equivalence PASS

### rosetta_3d-rendering_2025.1, forced ED

Command:

`python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6`

Artifacts:

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260519T162015614613Z.json`
- Summary: `tools/phase6/outputs/20260519T162015614613Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T162015614613Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Outcome:

- Status: succeeded
- Promoted: 0
- Replication type: `equivalent_driver_rewire_v1`
- Sandbox mode: `vivado_path_ensemble_rw_exact_delta`
- Worker count: 6, `bounded_thread_pool`
- Critical paths supplied: 64
- Unique selected skeletons: 4
- Sandbox candidates: 8 edits, 16 paired measurements
- All measurements complete/routed
- No-op worst RW delay: `2629.199920654297 ps`
- Edit worst RW delay: `2048.999969482422 ps`
- Sandbox delta: `-580.199951171875 ps`
- Sandbox selected an ED edit quickly; no rosetta timing hang occurred.
- Vivado signoff rejected with `equivalent_driver_source_relief_no_fmax_gain`, Fmax delta `-15.109384 MHz`.

## Current Sandbox Timing Process

1. Python/Vivado queries contest critical paths once and passes them to Java in `WorkerTimingContext`.
2. Clustered candidate generation produces a `ClusteredCandidate` with:
   - official apply plan factory,
   - direct sandbox edit plan factory,
   - structural ranking evidence.
3. `FinalConsiderationSetBuilder` builds the bounded final consideration set.
4. `SandboxRunner` receives the original DCP plus the direct `SandboxEditPlan` list.
5. For each candidate, `SandboxRunner` creates a paired no-op job and edit job using the same fixed timing intent.
6. Each `SandboxWorker` loads its own RapidWright `Design` from the original DCP; no mutable RapidWright objects are shared between workers. The `Design.readCheckpoint(...)` call is serialized because RapidWright checkpoint/EDIF import can race under parallel reads of the same bundle, but edit apply, route repair, and timing still run independently per worker after import.
7. The edit job applies generic ops, repairs declared route scope, and then runs timing.
8. `SandboxTimingMeasurement` selects the fixed top-K unique Vivado skeleton ensemble from `WorkerTimingContext`; `SandboxTimingIntent` fields are remap/resolution hints, not path-selection filters.
9. RapidWright measures the selected ordered skeletons on no-op and edited copies using `TimingGraph.getTimingEdgeOfPath(...)`.
10. `SandboxComparator` compares RW-to-RW only:
    - negative delta beyond the 2 ps deadband: edit may win,
    - tie/deadband: sandbox inconclusive and structural leader proceeds,
    - positive delta: no-op may win.
11. Vivado remains final signoff for real Fmax, route, hold, pulse, and equivalence.

## Remaining Risks

- The sandbox still cannot see a completely new unrelated post-edit worst path outside the fixed Vivado ensemble. Vivado signoff catches that.
- If Vivado reports many duplicate paths, the unique skeleton ensemble can be smaller than the configured 96-path supply.
- ED can improve the selected old skeletons while damaging global signoff timing; rosetta forced ED still demonstrates that Vivado must remain the final promotion truth.

## Additional K96 QA - 2026-05-19

### Source And Compile Checks

Commands run after raising the path budget to 96 and adding the checkpoint-import guard:

- `python -m pytest tests/unit/test_worker_feature_source.py -q -k generic_sandbox`
  - Result: `2 passed, 121 deselected`
- `python -m pytest tests/unit/test_config.py tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py -q`
  - Result: `44 passed, 11 subtests passed`
- `python -m pytest tests/unit/test_config.py tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/golden/test_replication_certificate_schema.py -q`
  - Result: `272 passed, 120 subtests passed`
- Direct Java compile with RapidWright jar from `fpl26_agent.config.discover_rapidwright_jar()`
  - Result: `JAVAC_EXIT=0`
  - Note: javac still emits the known Windows RapidWright jar close `AccessDeniedException` after successful compilation.
- `rg -n "getMaxDelayPath|bounded_affected_net_timing_model_worst_branch|bounded_critical_corridor_timing_graph_max_path|vivado_baseline_delay|datapathDelayNs\\(\\) \\+|pathTouchesAnchors|affected_branch|sandbox_corridor" java/rw_worker/src/main/java tests configs src -S`
  - Result: only source-test negative assertions; no production usage.
- `git diff --check`
  - Result: exit 0, with CRLF normalization warnings only.

### logicnets_jscl_2025.1, K96

Command:

`python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6`

Artifacts:

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260519T163430100963Z.json`
- Summary: `tools/phase6/outputs/20260519T163430100963Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T163430100963Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Outcome:

- Status: succeeded
- Promoted: 1
- Replication type: `lut_cell_replication_v1`
- Sandbox mode: `vivado_path_ensemble_rw_exact_delta`
- Worker count: 6, `bounded_thread_pool`
- Critical paths supplied: 96
- Unique selected skeletons: 27
- Sandbox candidates: 4 edits, 8 paired measurements
- All measurements complete/routed
- Sandbox status: `inconclusive`
- Decision reason: `clustered_sandbox_vivado_skeleton_timing_tie`
- No-op worst RW delay: `2330.0000610351562 ps`
- Edit worst RW delay: `2330.0000610351562 ps`
- Sandbox delta: `0.0 ps`
- Logged selection: `selected_by=structural_leader`
- Vivado promotion: `+0.979493 MHz`, equivalence PASS

### Regressed rosetta 3d DCP, K96 Forced ED

Input:

- Copied full DCP+EDIF bundle from `tools/phase6/outputs/20260516T203255553034Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/preserved_candidates/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain.{dcp,edf}`
- Temporary benchmark root: `tools/phase6/tmp/regressed_rosetta_3d_k96/`

Initial run without the `.edf` sidecar failed before planning at `rapidwright.reload_from`; that was a checkpoint-bundle setup error, not a sandbox result. After copying the sidecar too, the run succeeded.

Final command after checkpoint-import guard:

`python tools/phase6/run_recipe_portfolio_benchmark.py --benchmarks-root tools/phase6/tmp/regressed_rosetta_3d_k96 --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d_rendering_regressed_2025_1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6 --include-output-dcps`

Artifacts:

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260519T164745765991Z.json`
- Summary: `tools/phase6/outputs/20260519T164745765991Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260519T164745765991Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/logs/timeline.md`
- Plan: `tools/phase6/outputs/20260519T164745765991Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260519T164745765991Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
- Candidate: `tools/phase6/outputs/20260519T164745765991Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/artifacts/runs/rosetta_3d_rendering_regressed_2025_1/20260519T164745765991Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.candidate.json`
- Certificate: `tools/phase6/outputs/20260519T164745765991Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/artifacts/runs/rosetta_3d_rendering_regressed_2025_1/20260519T164745765991Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`

Outcome:

- Status: succeeded
- Promoted: 1
- Replication type: `equivalent_driver_rewire_v1`
- Sandbox mode: `vivado_path_ensemble_rw_exact_delta`
- Worker count: 6, `bounded_thread_pool`
- Critical paths supplied: 96
- Unique selected skeletons: 6
- Sandbox candidates: 8 edits, 16 paired measurements
- All measurements complete/routed after the checkpoint-import guard
- No-op worst RW delay: `2781.7999572753906 ps`
- Edit worst RW delay: `2162.300018310547 ps`
- Sandbox delta: `-619.4999389648438 ps`
- Vivado baseline on the regressed input: `255.754476 MHz`
- Vivado promoted output: `256.081946 MHz`
- Vivado promotion: `+0.327470 MHz`, equivalence PASS

This confirms the k96 fixed-ensemble sandbox can recover at least one preserved rosetta ED-regression checkpoint without the old full-design RapidWright timing hang.

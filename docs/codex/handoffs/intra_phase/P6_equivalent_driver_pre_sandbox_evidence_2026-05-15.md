# P6 Equivalent-Driver Pre-Sandbox Evidence - 2026-05-15

## Scope

Implemented Prompt 16: structured equivalent-driver pre-sandbox evidence and deterministic pre-sandbox ordering support.

This is evidence/ranking-only. It does not add config keys, Vivado attempts, TimingModel slots, or equivalent-driver sandbox runs. The one-leader sandbox pruning policy is unchanged.

## Code Changes

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Added `equivalent_driver_pre_sandbox_evidence_v1` for equivalent-driver candidates.
  - Evidence includes selected/affected net source and sink counts, selected-net route status, moved/retained sink counts, sink-partition proof status, structural proof source, equivalence relation type, partition cap status, and pre-sandbox rank components.
  - Candidate ordering now uses a discrete pre-sandbox confidence bucket before the existing planner score. The bucket only distinguishes complete versus incomplete structural evidence; no tunable scoring knobs were added.
  - Preliminary TimingModel output now backfills pre-sandbox expected moved-sink fields when available:
    - `equivalent_driver_expected_worst_moved_sink_delta`
    - `equivalent_driver_expected_average_moved_sink_delta`
    - `equivalent_driver_worst_retained_sink_risk`
  - Existing cap/partition rejections now carry structured equivalent-driver cap evidence.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
  - Candidate summaries now expose pre-sandbox evidence fields and sandbox policy/rank/prune fields.
  - Sandbox prune logic still forces only the rank-1 equivalent-driver leader and prunes the whole equivalent-driver tactic on complete regression or incomplete confidence.

- `docs/codex/interface_inventory.md`
  - Documented the diagnostic-only equivalent-driver pre-sandbox plan evidence fields.

- `tests/unit/test_worker_feature_source.py`
  - Added source-contract checks for pre-sandbox evidence fields, deterministic ordering tuple, and unchanged one-sandbox policy markers.

## Verification

Unit/source tests:

```text
python -m pytest tests/unit/test_worker_feature_source.py -q
106 passed, 6 subtests passed

python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q
215 passed, 63 subtests passed
```

Direct Java compile:

```text
javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main java/rw_worker/src/main/java/**/*.java
passed
```

The sandboxed compile again hit a Windows access-denied exception reading the RapidWright jar from Python site-packages. The direct compile outside the sandbox passed.

## Focused Smokes

### rosetta_3d-rendering_2025.1 forced equivalent-driver

- Run: `20260515T152621712959Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T152621712959Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260515T152621712959Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: structured rejection, `equivalent_driver_post_rewire_sandbox_regression`.
- Vivado opens/RW reloads: 1/1.
- Final-code rerun after cleanup: `20260515T154304062325Z`
  - Summary: `tools/phase6/outputs/20260515T154304062325Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/summary.md`
  - Plan: `tools/phase6/outputs/20260515T154304062325Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Same result: structured rejection, `equivalent_driver_post_rewire_sandbox_regression`, Vivado opens/RW reloads 1/1.
- Evidence:
  - `equivalent_driver_pre_sandbox_evidence` present.
  - selected net route status reported as `routed_has_pips`.
  - preliminary `equivalent_driver_expected_worst_moved_sink_delta` present.
  - sandbox leader evidence reports `equivalent_driver_sandbox_candidate_rank: 1` and `equivalent_driver_sandbox_status: complete`.
  - all equivalent-driver candidates pruned after sandbox regression.

### rosetta_digit-recognition_2025.1 forced equivalent-driver

- Run: `20260515T152839691292Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_digit-recognition_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T152839691292Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260515T152839691292Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: structured rejection, `equivalent_driver_post_rewire_sandbox_regression`.
- Vivado opens/RW reloads: 1/1.
- Evidence:
  - `equivalent_driver_pre_sandbox_evidence` present.
  - selected net route status reported as `routed_has_pips`.
  - preliminary `equivalent_driver_expected_worst_moved_sink_delta` present.
  - sandbox leader evidence reports rank 1 and complete sandbox status.

### logicnets_jscl_2025.1 mixed

- Run: `20260515T153008936246Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T153008936246Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260515T153008936246Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260515T153008936246Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
- Result: promoted short-cone, `+0.979493 MHz`, equivalence PASS, route/hold/pulse clean.
- Vivado opens/RW reloads: 2/2.
- Evidence:
  - selected TimingModel tactics remained bounded at 12 candidates.
  - planned Vivado attempts from ranker remained 1.
  - equivalent-driver sandbox was not triggered because equivalent-driver was not the cross-tactic leader.

### vtr_mcml_2025.1 forced FF regression canary

- Run: `20260515T153528717666Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T153528717666Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`
- Result: promoted FF-driver fanout, `+0.155375 MHz`, equivalence PASS, route/hold/pulse clean.
- Vivado opens/RW reloads: 2/2.

## Notes

- No new config key was added.
- No equivalent-driver sandbox budget change was made.
- `equivalent_driver_selected_net_route_status` is descriptive only. It is not used as signoff or as a new hard rejection.
- The unrelated pre-existing worktree change in `docs/codex/phase_briefs/P7_detour_move.md` was not touched.

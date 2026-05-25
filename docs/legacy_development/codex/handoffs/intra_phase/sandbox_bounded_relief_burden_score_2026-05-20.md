# Sandbox Bounded Relief/Burden Score - 2026-05-20

## Scope

Implemented the sandbox comparator model where no-op is candidate zero and every option is scored by the lowest worst RapidWright delay over the same bounded ensemble.

The bounded ensemble now contains:

- fixed Vivado critical-path skeletons as relief probes,
- explicit existing source-to-sink burden probes from sandbox edit intent,
- comparable existing-net burden probes from affected/rerouted/boundary/burdened nets.

`sandbox_delta_ps` is now derived evidence only. Candidate ordering is by `sandbox_worst_ensemble_delay_ps`; no-op wins only when its score is not beaten by an edit.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxTimingMeasurement.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxComparator.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxRunner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxTimingIntent.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/BurdenProbePath.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxMeasurement.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxResult.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxWorker.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredSandboxEditPlanFactory.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tests/unit/test_worker_feature_source.py`
- `tests/unit/test_clustered_replication.py`
- `tools/phase6/tmp/replay_generic_sandbox.py`

## Verification

Commands run:

- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q`
  - `195 passed, 86 subtests passed`
- Java worker direct compile with `javac` against the discovered RapidWright jar
  - passed
- `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/golden/test_replication_certificate_schema.py -q`
  - `261 passed, 120 subtests passed`

Benchmark run, per user correction to run only one:

- `python tools/phase6/run_recipe_portfolio_benchmark.py --benchmarks-root tools/phase6/outputs --include-output-dcps --filter logicnets_jscl_2025.1 --max-dcps 1 --scenarios replicate.clustered.medium --clustered-sandbox-enabled --compile-worker never`
  - artifact: `tools/phase6/outputs/20260520T140248862021Z/official_output/replicate.clustered.medium/`
  - status: succeeded
  - candidates: 1
  - promoted: 0
  - reject reason: `large_fanout_boundary_cost_dominates_q_savings`

Sandbox evidence from `rw_clustered_replication_plan_0001.json`:

- `sandbox_score_mode`: `lowest_worst_bounded_ensemble_delay`
- `sandbox_timing_mode`: `bounded_relief_burden_ensemble_worst_rw_delay`
- `sandbox_candidate_count`: 5
- `sandbox_parallel_candidate_count`: 6
- `sandbox_path_ensemble_size`: 18
- `noop_score_ps`: 2330.000061
- `best_edit_score_ps`: 2272.300110
- `sandbox_delta_ps`: -57.699951
- no-op burden probes: 30 resolved, 0 unresolved
- edit burden probes: 30 resolved, 0 unresolved on all five candidates
- selected by sandbox final chooser: FF controlled clone candidate

## Remaining Limitation

The benchmark proves the sandbox now uses non-empty burden probes and the slowest bounded ensemble score. It does not prove the selected FF edit improves Vivado signoff. Vivado rejected the candidate after the sandbox choice, which is consistent with the sandbox remaining an approximate bounded chooser rather than signoff truth.

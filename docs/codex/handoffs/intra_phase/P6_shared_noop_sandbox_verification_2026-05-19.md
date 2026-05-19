# P6 Shared No-Op Sandbox Verification - 2026-05-19

## Scope

Verified the current sandbox runner/comparator already implements the intended
shared no-op model for `vivado_path_ensemble_rw_exact_delta`.

No production code change was required in this seam.

## Code Facts Verified

- `SandboxTimingMeasurement.java`
  - Timing mode is `vivado_path_ensemble_rw_exact_delta`.
  - The selected path set is the fixed top-K unique Vivado critical path
    ensemble from `SandboxTimingIntent.criticalPaths()`.
  - Timing intent anchors are resolution hints, not path-selection filters.
  - No full-design `getMaxDelayPath`, candidate-specific path filter, or
    Vivado+RapidWright arithmetic is used.

- `SandboxRunner.java`
  - `jobsFor(...)` creates one `original_noop` job first.
  - Then it creates one edit job per sandbox edit plan.
  - The no-op job is submitted through the same executor path as edit jobs.

- `SandboxComparator.java`
  - Finds the shared no-op measurement.
  - Requires all edit jobs to be complete/routed before a no-op win is valid.
  - Computes `deltaPs = edit.sandboxVivadoSkeletonWorstDelayPs()
    - noop.sandboxVivadoSkeletonWorstDelayPs()`.

- `ReplicationCandidateEnvelope.java`
  - Logs `sandbox_original_noop_result` separately.
  - Logs `sandbox_results` with edit measurements only.
  - Logs `sandbox_candidate_count` as the edit count and
    `sandbox_parallel_candidate_count` from the runner job count.

## Verification Commands

```text
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q
71 passed, 31 subtests passed

javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main <all java/rw_worker sources>
exit code 0
```

The Java compiler still printed the known Windows RapidWright jar close
`AccessDeniedException`, but returned exit code 0 and emitted no Java compile
errors.

## Benchmarks

Both benchmarks used:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter <benchmark> --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

### logicnets_jscl_2025.1

Artifacts:

- Summary: `tools/phase6/outputs/20260519T214948631391Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T214948631391Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Result:

- Scenario succeeded and promoted `+0.979493 MHz`.
- `sandbox_candidate_count = 5`.
- `sandbox_parallel_candidate_count = 6`.
- `len(sandbox_results) = 5`.
- `sandbox_original_noop_result.original_noop = true`.
- No-op candidate order is `0`; edit rows are orders `1..5`.
- `sandbox_results` contains zero no-op rows.
- All five edit rows have `complete_and_routed=true`, `apply_succeeded=true`,
  and `route_repair_succeeded=true`.
- No-op and all edit jobs started at the same epoch millisecond, proving the
  no-op was submitted with the edit jobs to the bounded pool.
- No-op delay and best edit delay were both `2330.0000610351562 ps`, producing
  `sandbox_delta_ps = 0.0` and an inconclusive timing tie.

### vtr_mcml_2025.1

Artifacts:

- Summary: `tools/phase6/outputs/20260519T215354867125Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T215354867125Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Result:

- Scenario succeeded; no candidate promoted because no-op won the sandbox
  comparison.
- `sandbox_candidate_count = 5`.
- `sandbox_parallel_candidate_count = 6`.
- `len(sandbox_results) = 5`.
- `sandbox_original_noop_result.original_noop = true`.
- No-op candidate order is `0`; edit rows are orders `1..5`.
- `sandbox_results` contains zero no-op rows.
- All five edit rows have `complete_and_routed=true`, `apply_succeeded=true`,
  and `route_repair_succeeded=true`.
- No-op and all edit jobs started at the same epoch millisecond, proving the
  no-op was submitted with the edit jobs to the bounded pool.
- No-op delay was `9534.300003051758 ps`.
- Best edit delay was `9618.69995880127 ps`.
- `sandbox_delta_ps = 84.39995574951172 ps`, exactly
  `9618.69995880127 - 9534.300003051758`.

## Conclusion

The current shared no-op implementation is correct and provable in the emitted
plan artifacts. No candidate-specific no-op overlay is present.

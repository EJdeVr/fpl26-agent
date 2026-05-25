# P6 Sandbox Timing Benchmark Validation - 2026-05-19

## Scope

Validated the generic clustered sandbox after the `vivado_path_skeleton_delta`
timing refactor. Also tightened sandbox comments so they describe the current
single timing model: paired Vivado critical path skeleton timing from
`SandboxTimingIntent`, with no full-design RapidWright max-path timing and no
affected-branch/corridor fallback timing.

## Code Changes

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxTimingMeasurement.java`
  - Clarified that sandbox timing measures selected Vivado skeletons through a
    bounded TimingGraph built from skeleton nets plus `SandboxTimingIntent`
    anchors/remaps.
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxRunner.java`
  - Clarified paired no-op/edit measurement and removed stale "union corridor"
    wording.
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxComparator.java`
  - Clarified that invalid sandbox measurements are inconclusive and the base
    structural leader is used by the caller.

No behavior code changed in this validation pass.

## Tests And Compile

- `python -m pytest tests/unit/test_worker_feature_source.py -q -k generic_sandbox`
  - Result: `2 passed, 121 deselected`
- `python -m pytest tests/unit/test_clustered_replication.py -q`
  - Result: `27 passed, 11 subtests passed`
- Direct Java compile:
  - Command used the RapidWright jar from
    `fpl26_agent.config.discover_rapidwright_jar()`.
  - Result: exit code `0`.
  - Note: javac still prints the known Windows `AccessDeniedException` while
    closing the RapidWright jar, but compilation succeeds.
- Source absence check:
  - `rg -n "SandboxTimingCorridor|affected-branch|bounded_critical_corridor_timing_graph_max_path|sandbox_corridor_status|corridorPipCount" java/rw_worker/src/main/java/com/fpl26/rw/sandbox tests/unit/test_worker_feature_source.py`
  - Result: no production sandbox leftovers; only negative source-test
    assertions remain.

## Benchmark Notes

An initial non-escalated logicnets benchmark failed before DCP open because
Vivado could not install/load user apps outside the workspace sandbox:
`ERROR: [Common 17-356] Failed to install all user apps.` This was an
environment/sandbox startup failure, not a planner or sandbox timing failure.
The benchmark was rerun with outside-sandbox approval.

All benchmark runs below used:

- `--scenarios replicate.clustered.medium`
- `--max-dcps 1`
- `--compile-worker always`
- `--clustered-sandbox-enabled`
- `--clustered-sandbox-worker-count 6`

## Benchmark Results

### logicnets_jscl_2025.1

Command:

`python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6`

Artifacts:

- Records:
  `tools/phase6/outputs/phase6_recipe_benchmark_20260519T142010393306Z.json`
- Summary:
  `tools/phase6/outputs/20260519T142010393306Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Plan:
  `tools/phase6/outputs/20260519T142010393306Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Outcome:

- Status: succeeded
- Candidate count: 1
- Promoted: 1
- Replication type: `lut_cell_replication_v1`
- Sandbox mode: `vivado_path_skeleton_delta`
- Sandbox workers: 6, `bounded_thread_pool`
- Sandbox candidate count: 4 edit candidates, 8 paired measurements
- Sandbox winner: edit
- Best paired skeleton delta: `-109.39997863769531 ps`
- Route repair: all sandbox measurements had `route_repair_succeeded=true`,
  `unrouted_pin_count=0`
- Vivado result: promoted, `+0.979493 MHz`, equivalence PASS

### vtr_mcml_2025.1

Command:

`python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6`

Artifacts:

- Records:
  `tools/phase6/outputs/phase6_recipe_benchmark_20260519T142419274817Z.json`
- Summary:
  `tools/phase6/outputs/20260519T142419274817Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`
- Plan:
  `tools/phase6/outputs/20260519T142419274817Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Outcome:

- Status: succeeded
- Candidate count: 1
- Promoted: 1
- Replication type: `ff_driver_fanout_replication_v1`
- Sandbox mode: `vivado_path_skeleton_delta`
- Sandbox workers: 6, `bounded_thread_pool`
- Sandbox candidate count: 5 edit candidates, 10 paired measurements
- Sandbox winner: edit
- Best paired skeleton delta: `-292.30003356933594 ps`
- Route repair: all sandbox measurements had `route_repair_succeeded=true`,
  `unrouted_pin_count=0`
- Vivado result: promoted, `+0.155375 MHz`, equivalence PASS

### rosetta_3d-rendering_2025.1, forced ED

Command:

`python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6`

Artifacts:

- Records:
  `tools/phase6/outputs/phase6_recipe_benchmark_20260519T143032765217Z.json`
- Summary:
  `tools/phase6/outputs/20260519T143032765217Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/summary.md`
- Plan:
  `tools/phase6/outputs/20260519T143032765217Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Candidate:
  `tools/phase6/outputs/20260519T143032765217Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/artifacts/runs/rosetta_3d-rendering_2025.1/20260519T143032765217Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.candidate.json`

Outcome:

- Status: succeeded
- Candidate count: 1
- Promoted: 0
- Replication type: `equivalent_driver_rewire_v1`
- Sandbox mode: `vivado_path_skeleton_delta`
- Sandbox workers: 6, `bounded_thread_pool`
- Sandbox candidate count: 8 edit candidates, 16 paired measurements
- Sandbox winner: edit
- Best paired skeleton delta: `-580.199951171875 ps`
- Route repair: all sandbox measurements had `route_repair_succeeded=true`,
  `unrouted_pin_count=0`
- Vivado result: rejected with
  `equivalent_driver_source_relief_no_fmax_gain`, delta Fmax `-15.109384 MHz`
- Interpretation: sandbox ran quickly on the large ED case and did not hang.
  Vivado correctly remained final signoff and rejected the candidate.

## Current Sandbox Timing Behavior

The sandbox is not a global timing oracle. It compares safe structural
candidates by a paired local timing question:

1. Python/Vivado already collects top critical paths and sends them to Java as
   worker timing context.
2. A sandboxable action lowers a candidate to generic `SandboxEditPlan` data:
   edit operations, route repair scope, and `SandboxTimingIntent`.
3. `SandboxTimingIntent` tells the sandbox which Vivado path skeletons and
   generic anchors/remaps are relevant. It is not clustered-specific and can be
   used by future site-move or reroute-only actions.
4. `SandboxRunner` creates paired jobs for each candidate: one no-op copy and
   one edited copy, both using the same timing intent.
5. Each job loads its own RapidWright `Design` from the original DCP. No mutable
   RapidWright design objects are shared across workers.
6. The edited job applies generic operations and runs bounded route repair.
7. `SandboxTimingMeasurement` selects bounded Vivado path skeletons, builds a
   bounded RapidWright TimingGraph over the selected skeleton nets plus intent
   anchors/remaps, resolves the ordered path pins after the edit, and measures
   those Vivado skeletons.
8. `SandboxComparator` computes
   `edit_worst_skeleton_delay_ps - noop_worst_skeleton_delay_ps`.
   Negative beyond the 2 ps deadband means the edit can win. Ties or invalid
   measurements make the optional sandbox inconclusive, so the base structural
   leader is used. Positive deltas allow no-op to win.
9. Vivado fast gates, Fmax/WNS, and certificates remain final promotion truth.

## Remaining Risks

- Skeleton timing intentionally does not detect unrelated new worst paths.
  Vivado signoff catches those.
- RapidWright timing is still a local comparator, not Vivado timing.
- ED can improve the selected skeleton and still damage real Fmax, as shown by
  rosetta. The final Vivado gate handled this correctly.

# P6 Short-Cone Model-Positive Cap Bump Handoff - 2026-05-14

## Scope Completed
- Added an optional, config-governed short-cone model-positive changed-cell cap bump path.
- Default behavior remains disabled and therefore preserves current planning behavior.
- `max_changed_cells` and `max_changed_nets` remain hard apply/certificate caps.
- Added runtime diagnostics so a run records whether the bump was disabled, considered, accepted for TimingModel gating, or rejected by hard caps/budget.

## Required Issue Statement
8: Short-cone changed-cell cap is rigid

Current: replica limit is reduced by maxChangedCells / cone.cellCount(): ClusteredReplicationService.java (line 1498).

Why conservative: a 5- or 6-cell cone may be capped to very few replicas even when it has strong timing evidence.

Fix: keep the absolute cap hard, but add an optional model-positive cap bump for short-cone only, bounded by Vivado attempt budget and changed-net/cell evidence. This is lower priority because runtime can blow up fast.

## Implementation
- Added action/config keys:
  - `short_cone_model_positive_cap_bump_enabled`
  - `short_cone_model_positive_cap_bump_max_extra_replicas`
  - `short_cone_model_positive_cap_bump_min_benefit_ps`
  - `short_cone_model_positive_cap_bump_max_candidates`
- Defaults:
  - disabled,
  - max extra replicas `1`,
  - minimum effective TimingModel benefit `50.0 ps`,
  - max bump candidates `1`.
- Threaded the keys through:
  - `configs/action_presets.yaml`
  - `src/fpl26_agent/recipes/clustered_replication.py`
  - `src/fpl26_agent/sessions/rw_worker_client.py`
  - `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
  - `schemas/replication_certificate.schema.json`
  - unit fixtures/tests.
- Short-cone planning now builds a bounded bump partition stream when enabled:
  - ordinary candidate generation is unchanged,
  - bump partitions are only those beyond the ordinary changed-cell-derived replica limit,
  - candidate count is capped by `short_cone_model_positive_cap_bump_max_candidates`,
  - changed-cell and changed-net caps are checked before placement search,
  - over-cap bump candidates become diagnostics/rejections, not apply-invalid plans.
- Bump candidates that survive prechecks are marked `MODEL_ELIGIBLE` and must receive model-positive TimingModel evidence before they remain selectable.
- If TimingModel is disabled, unavailable, skipped, incomplete without useful output status, or below the configured benefit threshold, the bump candidate is pruned as:
  - `short_cone_model_positive_cap_bump_not_model_positive`.

## Safety Notes
- This seam does not widen global caps.
- Apply validation still checks `changedCells.size() <= max_changed_cells`.
- Apply validation still checks `changedNets.size() <= max_changed_nets`.
- Certificate validation still receives the normal selected planner caps.
- Topology proof, boundary proof, route/hold/pulse/equivalence gates were not weakened.
- Because the hard cell cap remains absolute, extra-replica bump candidates often have no legal headroom after the current `floor(max_changed_cells / cone_cell_count)` ordinary cap. In those cases the new path records `no_replica_headroom` or hard-cap diagnostics rather than admitting an invalid candidate.

## Diagnostics Added
- `short_cone_model_positive_cap_bump_diagnostics` in the short-cone search summary:
  - enabled flag,
  - max extra replicas,
  - min benefit ps,
  - max candidates,
  - considered count,
  - accepted-for-timing-gate count,
  - rejected count,
  - last rejection reason,
  - evidence samples,
  - `absolute_changed_caps_remain_hard=true`.
- Per-candidate fields for bump candidates:
  - `short_cone_model_positive_cap_bump_candidate`
  - `short_cone_model_positive_cap_bump_status`
  - `short_cone_model_positive_cap_bump_evidence`
  - `short_cone_model_positive_cap_bump_min_benefit_ps`

## Verification
- Unit/source tests:
  - `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `204 passed, 63 subtests passed`.
- Direct Java compile:
  - RapidWright jar discovered with `fpl26_agent.config.discover_rapidwright_jar()`.
  - All `java/rw_worker/src/main/java/**/*.java` compiled with `javac`.
  - Output path: `java/rw_worker/build/classes/java/main`.
  - Compile was run outside the sandbox so `javac` could read the RapidWright jar.

## Benchmark Smoke
- Command was run outside the sandbox:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm short_cone_replication_v1 --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
- Final records:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T162252194339Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T162252194339Z.md`
  - `tools/phase6/outputs/20260514T162252194339Z/logicnets_jscl_2025.1/replicate.clustered.medium/`
- Outcome:
  - Status: `succeeded`.
  - Selected type: `short_cone_replication_v1`.
  - Candidates: `1`.
  - Promoted: `1`.
  - Vivado opens: `2`.
  - Fmax delta: `+0.979493 MHz`.
  - Equivalence: `PASS`.
- Cap-bump diagnostics in selected plan:
  - `short_cone_model_positive_cap_bump_enabled=false`.
  - `considered=0`.
  - `accepted_for_timing_gate=0`.
  - `rejected=0`.
  - `absolute_changed_caps_remain_hard=true`.

## Assessment
- Default behavior is safe and explainable.
- The runtime artifact now makes it visible that the bump did not matter when disabled.
- The implementation is deliberately conservative: enabling the bump cannot bypass changed-cell/net caps, and model-positive proof is required before a bump candidate remains selectable.

## Open Risks
- With the current absolute cap semantics, many larger cones will still have no legal extra-replica headroom. This is expected under the requested hard-cap rule.
- To make cap bump materially useful for 5- or 6-cell cones beyond the current floor, a future seam would need a separate explicit short-cone changed-cell budget policy. That should be a human-approved policy change because it relaxes the current absolute cap behavior.

## Next Smallest Task
- Run a targeted disabled-vs-enabled diagnostic experiment on a design with multi-replica short-cone opportunities:
  - keep Vivado attempt budget at one,
  - enable only `short_cone_model_positive_cap_bump_enabled`,
  - inspect whether bump partitions are rejected for no headroom, changed-cell cap, changed-net cap, TimingModel coverage, or insufficient benefit.

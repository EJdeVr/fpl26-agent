# P6 FF Benefit Admission Tiers Handoff - 2026-05-14

## Summary
- Relaxed FF benefit-only planning gates while keeping exact safety/proof gates hard.
- Exact recovered FF fanout below 2 remains a hard precondition; fanout below `ff_green_fanout_threshold` but at or above `ff_model_eligible_min_fanout` now reaches scoring as `MODEL_ELIGIBLE` soft evidence.
- Converted large-fanout physical-benefit concerns into soft flags under the default `ff_large_fanout_benefit_gate_mode=timing_prune_only`; missing path-impact proof remains a hard rejection via `ff_no_path_impact_proof`.

## Code Changes
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
  - Replaced the hard `MIN_FF_DRIVER_FANOUT_FOR_REPLICATION=4` precondition with a hard recovered-fanout floor of 2 and a separate green threshold of 4.
  - Accepted candidate diagnostics now record post-scoring components so low-fanout/model-eligible soft evidence is visible.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
  - Added `ff_fanout_admission_status`, `ff_low_fanout_model_eligible`, `ff_soft_scoring_flags`, `ff_path_impact_proof`, `ff_path_impact_proof_status`, and `ff_load_relief_evidence`.
  - Large-fanout benefit concerns now emit soft flags:
    - `large_fanout_load_relief_without_critical_sink_move`
    - `large_fanout_borderline_geometry`
    - `large_fanout_clone_count_overhead`
    - `large_fanout_boundary_cost_dominates_q_savings`
  - `ff_no_path_impact_proof` remains hard when neither critical-sink movement nor original-net load relief is proven.
- `configs/action_presets.yaml`
  - Small/medium clustered-replication presets now use `ff_large_fanout_benefit_gate_mode: timing_prune_only`.
- Repo memory updated in `repo_map.md`, `dependency_map.md`, and `test_inventory.md`.

## Source Grounding
- AMD UG904 Physical Synthesis Phase supports treating critical-cell replication as not purely high-fanout driven; failing-path cells with far-apart loads can be candidates.
- TimingModel remains approximate pre-apply planner evidence only. Vivado route/hold/pulse/equivalence/Fmax remain final promotion truth.

## Verification
- Focused Python tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_action_presets.py tests/unit/test_rw_worker_client.py -q`
  - Result: `148 passed, 33 subtests passed`.
- Requested Python tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `192 passed, 61 subtests passed`.
- Java compile:
  - Direct `javac` over `java/rw_worker/src/main/java/**/*.java` against `fpl26_agent.config.discover_rapidwright_jar()`.
  - Sandboxed compile hit the known Windows jar `AccessDeniedException`; outside-sandbox direct compile passed.
- Benchmark smoke outside sandbox:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
  - Run: `20260514T110910378415Z`.
  - Outcome: promoted.
  - Fmax: `62.247121 -> 62.402496 MHz` (`+0.155375 MHz`).
  - WNS: `-14.527 -> -14.487 ns`.
  - Fast gate: route OK, hold OK (`hold_wns_ns=0.012`), pulse OK.
  - Equivalence: `PASS` via recipe certificate.
  - Route repair: `unrouted_pin_count_before=14`, `unrouted_pin_count_after=0`.
  - Selected FF evidence:
    - `planner_admission_tier=VIVADO_ELIGIBLE`
    - `ff_fanout_admission_status=green_fanout`
    - `ff_path_impact_proof=true`
    - `ff_path_impact_proof_status=critical_sink_moved`
    - `rw_timing_design_state=pre_apply_planning`
    - `rw_timing_not_post_route_signoff=true`
    - `rw_timing_pruned=false`

## Artifacts
- Benchmark summary:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T110910378415Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T110910378415Z.md`
- Timeline:
  - `tools/phase6/outputs/20260514T110910378415Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan/apply:
  - `tools/phase6/outputs/20260514T110910378415Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - `tools/phase6/outputs/20260514T110910378415Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`

## Follow-Up Notes
- This seam does not change FF primitive support, exact sink recovery, FF D/C/control/reset boundary proof, placement legality, certificate validation, or Vivado promotion gates.
- The benchmark did not select a low-fanout FF source; low-fanout behavior is covered by source/contract tests and will be exercised naturally by future forced FF sweeps.

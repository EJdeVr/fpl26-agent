# P6 Placement Proof Buckets - 2026-05-15

## Scope
- Added structured placement proof buckets for FF/LUT/short-cone placement search.
- Kept all hard placement legality checks intact: occupied BELs, incompatible BELs, site-wire conflicts, FF control-set conflicts, and unresolved/unknown failures still fail closed.
- Kept equivalent-driver sandbox/pruning behavior unchanged.

## Code Changes
- `ReplicationModels.PlacementTargetEvidence` now defines machine-readable placement buckets and flat evidence fields for target site/BEL, site type, occupied-site status, BEL occupancy/free proof, BEL type compatibility, required/conflicting site wires, FF control-set and clock-region compatibility, boundary route cost, RapidWright legality status, rejection detail, and placement quality score.
- `PlacementSearch` now records target evidence through a streaming `PlacementBucketCollector` that keeps aggregate counts plus capped rejected samples instead of retaining every target row. This fixed the first smoke's placement-index heap blow-up while keeping bucket diagnostics.
- Legal targets are bucketed as `empty_site_legal` or `occupied_site_legal_bel_available`. Rejected targets are bucketed as `occupied_bel`, `incompatible_bel_type`, `site_wire_unavailable`, `ff_control_set_mismatch`, `clock_region_mismatch`, `boundary_route_cost_too_high`, `target_outside_search_radius`, `rapidwright_legality_failure`, or `unknown_or_unclassified_failure`.
- `ClusteredReplicationService` now emits placement bucket summaries in no-plan responses, tactic search summaries, runtime counters, and successful plan payloads. Successful plans also expose `placement_bucket_collection_mode=streaming_counts_capped_samples` and `placement_failure_bucket_sample_limit=24`.
- `ReplicationCandidateEnvelope` forwards placement bucket fields into candidate summaries.

## Verification
- `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - `217 passed, 63 subtests passed`
- Direct Java compile with `javac` and `fpl26_agent.config.discover_rapidwright_jar()` passed outside the sandbox.

## Focused Benchmark Evidence
- Forced FF placement smoke:
  - Run: `20260515T122739622500Z`
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T122739622500Z.json`
  - Timeline: `tools/phase6/outputs/20260515T122739622500Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan: `tools/phase6/outputs/20260515T122739622500Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Outcome: valid no-apply planner rejection by `cross_tactic_insufficient_rank_score`; no worker exit/OOM. Placement evidence includes `placement_failure_bucket_counts={'occupied_bel': 16837, 'site_wire_unavailable': 13520}`, `placement_empty_site_legal_count=661344`, `placement_occupied_site_legal_count=96443`, and 24 capped rejected samples with site/BEL, required/conflicting site wires, BEL-free status, and rejection detail.
- Mixed placement/apply smoke:
  - Run: `20260515T123006448326Z`
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T123006448326Z.json`
  - Timeline: `tools/phase6/outputs/20260515T123006448326Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan: `tools/phase6/outputs/20260515T123006448326Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Apply: `tools/phase6/outputs/20260515T123006448326Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
  - Certificate: `tools/phase6/outputs/20260515T123006448326Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/runs/logicnets_jscl_2025.1/20260515T123006448326Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
  - Equivalence: `tools/phase6/outputs/20260515T123006448326Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/equivalence/logicnets_jscl_2025.1/20260515T123006448326Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.equivalence.json`
  - Outcome: promoted short-cone candidate, Fmax `403.551251 -> 404.530744 MHz` (`+0.979493 MHz`), route/hold/pulse fast gate clean, certificate written, equivalence `PASS`. Selected target `SLICE_X39Y275/B6LUT` is bucketed `empty_site_legal` with free BEL, compatible BEL type, empty conflicting site-wire list, FF control set/clock-region compatibility true, boundary route cost `0.0`, and placement quality score `1.0`. Aggregate placement failures include `clock_region_mismatch`, `occupied_bel`, and `site_wire_unavailable`.

## Notes
- The first smoke attempts before the streaming collector failed with Java heap exhaustion because full per-target evidence rows were retained during large existing placement-index scans. The final implementation stores counts plus capped samples only; reruns no longer show `OutOfMemory`, `returncode=1`, or `RapidWright worker exited`.
- Placement target counts in the aggregate summaries expose the existing all-device placement-index breadth; this prompt did not widen the search or add Vivado attempts. Future runtime work should reduce the underlying placement-index breadth rather than hiding the diagnostic counts.

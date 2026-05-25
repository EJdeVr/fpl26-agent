# P6 Cross-Tactic Replication Candidate Envelope Handoff - 2026-05-14

## Summary
- Added `ReplicationCandidateEnvelope` as the shared final-selection surface for FF, LUT, short-cone, and equivalent-driver clustered-replication candidates.
- Preserved separate tactic generation and forced tactic calls; each forced `selectPlanJson(...)` path now degenerates to a one-tactic envelope pool.
- Mixed clustered replication now ranks selectable candidates together instead of returning the first available tactic in fixed FF/equivalent/short-cone/LUT order.

## Code Changes
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
  - New common envelope with replication type, source identity, planner score, admission tier, changed-object counts, TimingModel fields, timing-pruned flag, tactic score components, deterministic tie-breaker, and plan factory.
  - Shared comparator excludes `HARD_REJECT` and timing-pruned candidates, then ranks by admission tier, complete TimingModel status, RW timing ordering score, planner score, critical-sink movement, changed cell/net count, and deterministic tactic/source ties.
  - Shared selector handles same-run suppressed scopes without tactic-specific priority.
- `ClusteredReplicationService.java`
  - Collects FF, equivalent-driver, short-cone, and LUT envelopes into one pool and calls the shared selector.
  - Wraps equivalent-driver rewire as a neutral zero-change `VIVADO_ELIGIBLE` envelope rather than a silent priority bypass.
- `ff/FfDriverFanoutReplication.java`, `lut/LutCellReplicationPlanner.java`, `shortcone/ShortConeReplicationPlanner.java`
  - Added `candidateEnvelopes(...)` emitters while keeping existing forced `selectPlanJson(...)` methods.
  - Selected candidate score components now include `cross_tactic_candidate_ranker`, `cross_tactic_final_rank`, and `cross_tactic_ranked_candidate_count`.

## Verification
- Requested unit/source slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_replication_certificates.py -q`
  - Result: `194 passed, 61 subtests passed`.
- Java compile:
  - Direct `javac` over `java/rw_worker/src/main/java/**/*.java` using `fpl26_agent.config.discover_rapidwright_jar()`.
  - Sandboxed compile hit jar `AccessDenied`; outside-sandbox compile passed.
- Mixed benchmark smoke outside sandbox:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
  - Run: `20260514T115748496449Z`.
  - Outcome: promoted.
  - Fmax: `403.551251 -> 404.530744 MHz` (`+0.979493 MHz`).
  - WNS: `-0.978 -> -0.972 ns`.
  - Fast gate: route OK, hold OK (`hold_wns_ns=0.077`), pulse OK.
  - Equivalence: `PASS`.
  - Selected candidate: `short_cone_replication_v1`, `cross_tactic_final_rank=1`, `cross_tactic_ranked_candidate_count=216`, `planner_admission_tier=VIVADO_ELIGIBLE`, `rw_timing_model_status=complete`, `rw_timing_pruned=false`.

## Artifacts
- Benchmark summary:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T115748496449Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T115748496449Z.md`
- Timeline:
  - `tools/phase6/outputs/20260514T115748496449Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan/apply/certificate/equivalence artifacts remain under:
  - `tools/phase6/outputs/20260514T115748496449Z/logicnets_jscl_2025.1/replicate.clustered.medium/`

## Follow-Up Notes
- Apply, certificate, route/hold/pulse, equivalence, and Vivado Fmax gates were not weakened.
- Tactic-local ranking and search summaries remain intact; cross-tactic evidence is additive.
- Equivalent-driver is explicitly documented as neutral zero-change envelope participation, not hidden fixed priority.

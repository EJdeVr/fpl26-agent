# P6 FF Local Timing Ranker Handoff

## Context
- Started from clean git status at `b81ad56` (`Allocate TimingModel budget by diversity`).
- Prior cross-tactic ranking already used effective timing value before completeness, but FF tactic-local `timingRankedIfEnabled(...)` still split complete estimates ahead of incomplete estimates.
- Goal: keep all FF legality, boundary/control, certificate, route/hold/pulse/equivalence, and Vivado gates unchanged while preventing a complete-but-poor FF TimingModel estimate from burying an incomplete-but-better FF candidate.

## Code Changes
- `FfDriverFanoutReplication`
  - Replaced the local complete/incomplete partition with an effective-score comparator.
  - FF local rank policy is `effective_timing_value_before_completeness_v1`.
  - Ranking uses useful `rw_timing_candidate_ordering_score`/partial ordering score when available.
  - Candidates without useful TimingModel ordering fall back to planner score minus the existing incomplete-timing confidence penalty.
  - Completeness is now tie-break/confidence evidence, not the primary sort key.
  - Strong TimingModel pruning remains unchanged: `TimingEstimatePruning` still controls `rw_timing_pruned`, and pruned FF candidates are rejected before envelope emission.
  - Plan metadata and `planner_score_components` now include `ff_local_effective_rank_score`, `ff_local_rank_score_source`, `ff_local_timing_confidence`, completeness flags, fallback flag, and rank penalties.
- `ReplicationCandidateEnvelope`
  - Candidate summaries and selected-candidate evidence expose the FF local rank fields so vtr-style FF target choices are explainable from bounded summaries, not only the full plan component blob.
- `tests/unit/test_worker_feature_source.py`
  - Added source regressions proving the old complete/incomplete FF local partition is absent, effective score is compared before completeness, planner fallback uses the confidence penalty, and summary evidence fields are emitted.
- Repo memory updated:
  - `docs/codex/repo_map.md`
  - `docs/codex/dependency_map.md`
  - `docs/codex/interface_inventory.md`
  - `docs/codex/test_inventory.md`

## Verification
- Requested unit slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q`
  - Result: `178 passed, 47 subtests passed`.
- Direct Java compile:
  - Discovered RapidWright jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled `java/rw_worker/src/main/java/**/*.java` to `java/rw_worker/build/classes/java/main` with direct `javac`.
  - Sandboxed compile hit the known jar access-denied failure; outside-sandbox direct compile passed.

## Benchmark Smoke
- Outside-sandbox focused FF smoke:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
  - Result artifact: `tools/phase6/outputs/phase6_recipe_benchmark_20260514T224635341363Z.json`.
  - Scenario summary: `Status: succeeded`, `Candidates: 1`, `Promoted: 1`, delta Fmax `+0.155375 MHz`.
  - Plan/apply check: selected target `SLICE_X57Y81/AFF`; plan/apply evidence includes `ff_local_ranker_policy=effective_timing_value_before_completeness_v1`, `ff_local_effective_rank_score=0.088449`, `ff_local_rank_score_source=planner_score_incomplete_timing_fallback`, and `ff_local_timing_confidence=unavailable`.

## Notes
- No benchmark-specific code was added.
- RapidWright TimingModel remains planner-only. It is still not Vivado signoff, certificate proof, equivalence proof, hold/pulse evidence, or Fmax/WNS truth.
- FF boundary/control/source/sink proof and apply/certificate semantics were not changed.

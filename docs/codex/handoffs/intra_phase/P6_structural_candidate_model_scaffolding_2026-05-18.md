# P6 Structural Candidate Model And Ranker Scaffolding

Date: 2026-05-18

## Scope

Added compile-tested structural clustered-replication candidate/ranker scaffolding.
This seam intentionally does not wire the new model into production planner
selection. The existing `ReplicationCandidateEnvelope.selectPlanJson` path
remains the active FF/LUT/short-cone/equivalent-driver selector.

## Context Read

- `AGENTS.md`
- `docs/codex/README.md`
- `docs/codex/phase_briefs/P6_clustered_replication.md`
- latest P6 handoff:
  `docs/codex/handoffs/intra_phase/P6_equivalent_driver_current_wiring_timing_baseline_2026-05-16.md`
- current clustered-replication Java planner/ranker sources
- `tests/unit/test_worker_feature_source.py`

## Implementation

Created scaffold-only structural model files under
`java/rw_worker/src/main/java/com/fpl26/rw/edit/`:

- `ClusteredCandidate.java`
- `FunctionalProof.java`
- `StructuralImpact.java`
- `StructuralImpactClass.java`
- `EditSize.java`
- `ReplicationTactic.java`
- `StructuralRanker.java`
- `FinalConsiderationSetBuilder.java`
- `StructuralRankEvidence.java`
- `CandidatePlanFactory.java`

The new model separates:

- binary functional proof admission/rejection,
- structural impact evidence,
- edit-size evidence,
- deterministic tactic identity and tie-break keys.

`StructuralRanker` exposes tactic-local and global structural comparators for
future wiring. It does not import or reference `TimingEstimateService`,
`TimingEstimateModels`, `TimingModel`, `rw_timing_*`, or
`cross_tactic_effective_rank_score`.

`FinalConsiderationSetBuilder` is scaffolded with a single global consideration
cap and no per-tactic cap. It is not wired into production selection.

Updated `docs/codex/repo_map.md` to record the new scaffold files and their
non-production status.

## Production Behavior

Unchanged in this seam.

Root-level source evidence:

- `tests/unit/test_worker_feature_source.py` now asserts the new scaffold files
  exist and the new ranker is timing-free.
- The same test asserts `ClusteredReplicationService.java` still references
  `ReplicationCandidateEnvelope.selectPlanJson`.
- The same test asserts `ClusteredReplicationService.java` does not reference
  `StructuralRanker.rankGlobally` or `FinalConsiderationSetBuilder`.
- Manual source grep found no production planner references to
  `StructuralRanker`, `FinalConsiderationSetBuilder`, or `ClusteredCandidate`
  in the FF/LUT/short-cone/equivalent-driver planner files.

## Verification

- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - Result: `122 passed, 34 subtests passed in 0.89s`
- Direct Java compile with `javac` and
  `fpl26_agent.config.discover_rapidwright_jar()`
  - First sandboxed run hit the known RapidWright jar close
    `AccessDeniedException`.
  - Outside-sandbox rerun completed successfully.
- Re-ran `python -m pytest tests/unit/test_worker_feature_source.py -q`
  after the repo-map update and fail-closed constructor cleanup.
  - Result: `122 passed, 34 subtests passed in 0.84s`
- Re-ran direct Java compile outside sandbox after the final Java cleanup.
  - Result: pass

## Benchmark

No benchmark was run. This prompt is scaffold-only and no production planner
selection, ranking, timing, routing, certificate, confidence, apply, or Vivado
gate behavior is wired to the new classes. The source test and manual grep
prove the active planner selection path remains unchanged.

## Remaining Risks

- The scaffold is intentionally unused. The next behavior seam must convert one
  or more tactic emitters to `ClusteredCandidate` and then re-run focused
  benchmarks because selection behavior will change at that point.
- `ReplicationCandidateEnvelope`, TimingModel allocation, and the ED-only
  sandbox confidence path remain active until the later replacement prompts.

## Commit

Commit required after verification.

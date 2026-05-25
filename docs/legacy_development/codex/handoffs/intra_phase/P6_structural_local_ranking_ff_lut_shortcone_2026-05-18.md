# P6 Structural Local Ranking For FF/LUT/Short-Cone

Date: 2026-05-18

## Scope

Converted FF, LUT, and short-cone tactic-local ranking away from local
TimingModel rank paths and into the shared structural candidate/ranker model.
This seam intentionally does not replace the full cross-tactic envelope ranker
or the equivalent-driver sandbox path.

## Context Read

- `AGENTS.md`
- `docs/codex/phase_briefs/P6_clustered_replication.md`
- latest prior handoff:
  `docs/codex/handoffs/intra_phase/P6_structural_candidate_model_scaffolding_2026-05-18.md`
- FF/LUT/short-cone planner and scoring sources
- recent vtr, logicnets, and rosetta_digit benchmark summaries and plan logs

## Implementation

- `StructuralImpact` now carries `critical_path_rank` as deterministic
  current-design impact evidence.
- `StructuralRanker` ranks clone tactics by structural impact class,
  current critical-path rank, moved critical sinks, source fanout/span relief,
  placement/boundary classes, edit size, and deterministic key.
- `FfDriverFanoutReplication`, `LutCellReplicationPlanner`, and
  `ShortConeReplicationPlanner` now build `ClusteredCandidate` mirrors for
  accepted candidates and use `StructuralRanker.rankForTactic(...)` for local
  ordering.
- Removed tactic-local use of `timingRankedIfEnabled`, `rw_timing_rank`,
  `rw_timing_candidate_ordering_score`, FF local effective timing rank, and
  local timing completeness/fallback rank boosts from those planner paths.
- Plan JSON now emits structural local-rank evidence:
  `structural_rank_policy`, `structural_impact_class`, `critical_path_rank`,
  `source_fanout_drop`, `source_span_drop`, `placement_quality_class`,
  `boundary_repair_class`, `edit_size`, and
  `tactic_local_structural_rank`.
- `ReplicationCandidateEnvelope` still owns shared cross-tactic selection, but
  suppresses legacy FF-local timing-rank fields for structural-rank candidates.

## Regression Fix During Benchmarking

The first logicnets smoke after the initial structural conversion selected a
path-rank-11 LUT candidate and rejected with
`route_repair_changed_criticality_unfavorably`. The promoted baseline had
targeted the rank-1 critical path. Root cause: the structural comparator
treated all direct critical-sink moves as equal and preferred larger route-span
relief, so it did not distinguish current critical-path rank.

Fix: add `critical_path_rank` to structural impact and compare lower positive
rank before source fanout/span relief. This is deterministic Vivado critical
path evidence from the current design, not RapidWright TimingModel output and
not proof-completeness scoring.

## Verification

- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - Result before full suite: `121 passed, 34 subtests passed in 0.91s`
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Final result after critical-path-rank fix:
    `242 passed, 95 subtests passed in 3.91s`
- Direct Java compile with `javac` and
  `fpl26_agent.config.discover_rapidwright_jar()`
  - Sandboxed compile first reproduced the known RapidWright jar close
    `AccessDeniedException`.
  - Outside-sandbox direct `javac` reruns passed after each Java change.

## Benchmarks

Benchmarks were run outside the filesystem sandbox with user-approved
Vivado/RapidWright execution.

Final-code smoke artifacts:

- vtr FF-only:
  - Command:
    `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
  - Records:
    `tools/phase6/outputs/phase6_recipe_benchmark_20260518T130855341512Z.json`
  - Summary:
    `tools/phase6/outputs/phase6_recipe_benchmark_20260518T130855341512Z.md`
  - Scenario artifacts:
    `tools/phase6/outputs/20260518T130855341512Z/vtr_mcml_2025.1/replicate.clustered.medium/`
  - Result: succeeded, 1 candidate, 1 promoted, +0.155375 MHz,
    equivalence PASS, Vivado opens 2, RW reloads 2.
  - Baseline comparison:
    `20260515T174956793869Z` also promoted +0.155375 MHz.

- logicnets mixed:
  - Command:
    `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
  - Records:
    `tools/phase6/outputs/phase6_recipe_benchmark_20260518T130522246285Z.json`
  - Summary:
    `tools/phase6/outputs/phase6_recipe_benchmark_20260518T130522246285Z.md`
  - Scenario artifacts:
    `tools/phase6/outputs/20260518T130522246285Z/logicnets_jscl_2025.1/replicate.clustered.medium/`
  - Result: succeeded, 1 candidate, 1 promoted, +0.979493 MHz,
    equivalence PASS, Vivado opens 2, RW reloads 2.
  - Baseline comparison:
    `20260515T193208372776Z` also promoted +0.979493 MHz.

- rosetta_digit mixed:
  - Command:
    `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter rosetta_digit-recognition_2025.1 --max-dcps 1 --compile-worker always`
  - Records:
    `tools/phase6/outputs/phase6_recipe_benchmark_20260518T131348393154Z.json`
  - Summary:
    `tools/phase6/outputs/phase6_recipe_benchmark_20260518T131348393154Z.md`
  - Scenario artifacts:
    `tools/phase6/outputs/20260518T131348393154Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/`
  - Result: succeeded, 1 candidate, 0 promoted, valid rejection
    `route_repair_changed_criticality_unfavorably`, -3.071458 MHz,
    Vivado opens 3, RW reloads 2.
  - Baseline comparison:
    `20260515T180710137494Z` also rejected with the same rejection class,
    but with -13.365688 MHz.

Required plan/apply/timeline evidence was inspected for each final run. Plan
JSON contains the structural local-rank fields, fast gates stayed route/hold
pulse clean, certificates were written, and equivalence passed on promoted
candidates. Valid rosetta rejection is planner/signoff evidence, not a
code/infrastructure failure.

## Updated Repo Memory

- `docs/codex/repo_map.md` now records that FF/LUT/short-cone local ranking
  uses the structural candidate/ranker model and that `ClusteredCandidate`,
  `StructuralImpact`, and `StructuralRanker` are no longer scaffold-only for
  those local rank paths.

## Remaining Risks

- Cross-tactic arbitration still runs through `ReplicationCandidateEnvelope`
  and is intentionally not fully replaced in this prompt.
- Equivalent-driver ranking and the ED-only sandbox path are unchanged.
- TimingModel scoring/pruning diagnostics still exist in scoring helpers where
  generated; they no longer drive FF/LUT/short-cone tactic-local ordering.

## Commit

Commit required after verification.

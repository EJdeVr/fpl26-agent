# P6 Short-Cone Forced Benchmarks - 2026-05-13

## Context
- Continued from `P6_short_cone_diagnostics_2026-05-13.md`.
- Goal: run forced `short_cone_replication_v1` benchmarks under `replicate.clustered.medium` and fix any vague artifact-backed outcomes.
- TimingModel remains comparative pre-Vivado planner evidence only. No post-RWRoute timing probe was added or used.

## Changes
- Fixed the no-plan error payload in `ClusteredReplicationService.plan(...)` so failed clustered-replication planning now includes a top-level `short_cone_search_summary` beside FF/LUT summaries.
- The no-plan short-cone summary is assembled from existing `PlannerDiagnostics` counters and short-cone rejected-candidate summaries. It records active caps, timing-estimate params, rejected counts by reason, and representative short-cone rejection samples without changing planner/apply behavior.
- Added source-level unit coverage that the no-plan path emits `short_cone_search_summary`.
- Updated repo memory to document the no-plan diagnostic contract and the forced benchmark evidence.

## Benchmark Runs
- `20260513T170720911428Z` / `ispd16_example2_2025.1` / `replicate.clustered.medium`
  - Outcome: rejected before mutation.
  - Reason: `short_cone_boundary_cost_unfavorable`.
  - Evidence: plan summary reports 2 short-cone sources searched, 40 cones discovered, 60 partitions, 4800 placements, 1440 candidate topologies rejected, and reason counts including `short_cone_clone_count_no_marginal_benefit` and `short_cone_boundary_cost_unfavorable`.
  - Representative candidates include score components, boundary evidence, placement targets, active caps, topology thresholds, geometry slack status, and TimingModel markers as planner-only evidence.
- `20260513T171239383439Z` / `vtr_mcml_2025.1` / `replicate.clustered.medium`
  - Outcome: rejected before mutation.
  - Reason: `short_cone_discovery_failed`.
  - Evidence: plan summary reports 6 short-cone sources searched, 0 cones discovered, 120 discovery rejections, and active cap evidence. Representative samples name `short-cone exceeds max_cone_cells`.
- `20260513T171504357591Z` / `rosetta_3d-rendering_2025.1` / `replicate.clustered.medium`
  - Outcome: rejected before mutation.
  - Reason: `short_cone_discovery_failed`.
  - Evidence: plan summary reports 1 short-cone source searched, 0 cones discovered, 20 discovery rejections, and active cap evidence. Representative sample names a control-like boundary input net: `ap_enable_reg_pp0_iter1`.

## Artifact Notes
- The first sandboxed attempt hit the known Vivado startup `load_features` failure, so requested benchmarks were run outside the sandbox with approval.
- A transient compile failure exposed the missing parsed `ReplicationActionParams` in the new no-plan summary path; fixed before the final benchmark runs.
- No apply, certificate, or equivalence artifacts were produced for the final three runs because all outcomes rejected before mutation with exact plan evidence.
- Cleaned generated `.dcp`/`.edf` binaries from this session's benchmark output/work directories after inspection. JSON, Markdown, candidate, plan, timeline, and summary artifacts remain.

## Verification
- `python -m pytest tests/unit/test_worker_feature_source.py -q` -> passed, 75 tests, 6 subtests.
- Direct `javac` worker compile against the RapidWright standalone jar -> exit 0. The compiler still prints the known Windows/RapidWright jar close warning after success.
- `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm short_cone_replication_v1 --filter ispd16_example2 --max-dcps 1 --compile-worker always` -> succeeded, rejected with evidence.
- `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm short_cone_replication_v1 --filter vtr_mcml --max-dcps 1 --compile-worker always` -> succeeded, rejected with evidence.
- `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm short_cone_replication_v1 --filter rosetta_3d-rendering --max-dcps 1 --compile-worker always` -> succeeded, rejected with evidence.
- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q` -> passed, 176 tests, 61 subtests.

## Notes For Next Seam
- The current forced short-cone outcomes are all pre-mutation rejections, not clean-topology no-gain cases. The no-gain short-cone diagnosis path still has unit coverage from the previous seam but was not exercised by these three designs.
- `vtr_mcml` and `rosetta_3d-rendering` mostly demonstrate conservative discovery/admission caps; `ispd16_example2` reaches deeper ranked topology scoring and is the better artifact to inspect for boundary/score threshold behavior.
- No benchmark-specific hardcoding or threshold tuning was added.

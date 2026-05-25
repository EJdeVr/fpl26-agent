# P6 LUT runtime regression benchmark handoff

## Scope Completed
- Ran the requested forced `lut_cell_replication_v1` benchmark smokes under `replicate.clustered.medium` for:
  - `rosetta_3d-rendering_2025.1`
  - `vtr_mcml_2025.1`
  - `ispd16_example2_2025.1`
- Inspected timeline MD/JSON, clustered-replication plan JSON, candidate JSON, benchmark summary JSON/MD, and checked for apply, certificate, and equivalence artifacts.
- Compared current runtime counters against recent pre-optimization and intermediate artifacts when present.
- Deleted unneeded generated DCP binaries for the three successful current runs after analysis; JSON/MD/candidate artifacts were kept.

## Successful Current Runs
| Benchmark | Run ID | Elapsed(s) | Plan(s) | Candidate | Promotion | Rejection |
|---|---:|---:|---:|---:|---:|---|
| `rosetta_3d-rendering_2025.1` | `20260513T185923979450Z` | `51.961` | `0.766` | `1` | `0` | `unrecoverable_source_net_sinks` |
| `vtr_mcml_2025.1` | `20260513T190043042252Z` | `116.921` | `21.953` | `1` | `0` | `rw_timing_estimate_boundary_cost_exceeds_output_savings` |
| `ispd16_example2_2025.1` | `20260513T190306755748Z` | `242.667` | `15.551` | `1` | `0` | `replica_not_closer_to_critical_sink` |

All three current runs compiled the RapidWright worker with `--compile-worker always`, opened Vivado once, reloaded RapidWright once, and stopped at `iteration_bound`.

## Artifact Coverage
- Current rosetta artifacts:
  - Summary JSON/MD: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T185923979450Z.json`, `tools/phase6/outputs/phase6_recipe_benchmark_20260513T185923979450Z.md`
  - Scenario summary: `tools/phase6/outputs/20260513T185923979450Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/summary.md`
  - Timeline: `tools/phase6/outputs/20260513T185923979450Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan: `tools/phase6/outputs/20260513T185923979450Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Candidate: `tools/phase6/outputs/20260513T185923979450Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/artifacts/runs/rosetta_3d-rendering_2025.1/20260513T185923979450Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.candidate.json`
- Current vtr artifacts:
  - Summary JSON/MD: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T190043042252Z.json`, `tools/phase6/outputs/phase6_recipe_benchmark_20260513T190043042252Z.md`
  - Scenario summary: `tools/phase6/outputs/20260513T190043042252Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`
  - Timeline: `tools/phase6/outputs/20260513T190043042252Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan: `tools/phase6/outputs/20260513T190043042252Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Candidate: `tools/phase6/outputs/20260513T190043042252Z/vtr_mcml_2025.1/replicate.clustered.medium/artifacts/runs/vtr_mcml_2025.1/20260513T190043042252Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.candidate.json`
- Current ispd artifacts:
  - Summary JSON/MD: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T190306755748Z.json`, `tools/phase6/outputs/phase6_recipe_benchmark_20260513T190306755748Z.md`
  - Scenario summary: `tools/phase6/outputs/20260513T190306755748Z/ispd16_example2_2025.1/replicate.clustered.medium/summary.md`
  - Timeline: `tools/phase6/outputs/20260513T190306755748Z/ispd16_example2_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan: `tools/phase6/outputs/20260513T190306755748Z/ispd16_example2_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Candidate: `tools/phase6/outputs/20260513T190306755748Z/ispd16_example2_2025.1/replicate.clustered.medium/artifacts/runs/ispd16_example2_2025.1/20260513T190306755748Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.candidate.json`
- No current run produced `rw_clustered_replication_apply_*.json`, replication certificate JSON, or equivalence JSON because all three rejected before mutation.

## Runtime Counters
| Benchmark | LUT sources | Partitions | Partitions searched | Placement targets | Topologies | Boundary precheck | Index builds | Index targets | Cache hits/misses | TimingModel |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| rosetta | `5` | `0` | `0` | `0` | `0` | `20/20 rejected` | `0` | `0` | `95/5` | `0` |
| vtr | `22` | `320` | `3` | `24` | `24` | `0/120 rejected` | `120` | `46,294,080` | `418/22` | `1 complete/pruned` |
| ispd | `3` | `60` | `2` | `24` | `24` | `0/40 rejected` | `40` | `801,920` | `57/3` | `0` |

## Comparison To Recent Artifacts
- rosetta:
  - Pre-full optimization run `20260513T141443244196Z`: plan `4.729s`, `160` partitions searched, `3,960` placement targets, `2,880` topologies, rejection `lut_input_boundary_control_like`.
  - Post-budget/pre-precheck run `20260513T182259171710Z`: plan `17.678s`, `160` partitions, `33` placement targets, `24` topologies, `20` placement-index builds.
  - Post-precheck run `20260513T183830836857Z`: plan `1.626s`, `20/20` boundary precheck rejects, zero partition/placement/topology work.
  - Current run: plan `0.766s`, same zero partition/placement/topology work plus `95/5` source-fact cache hits/misses.
- vtr:
  - Earlier pre-index/budget-style run `20260513T180510148366Z`: elapsed `316.391s`, plan `34.798s`, rejected after route repair changed criticality unfavorably.
  - Prior source-cache smoke `20260513T185315711553Z`: elapsed `130.093s`, plan `22.514s`, `24` topologies, `418/22` cache hits/misses, TimingModel-pruned rejection.
  - Current run: elapsed `116.921s`, plan `21.953s`, same bounded topology/cache behavior and same TimingModel-pruned rejection.
- ispd:
  - Pre-budget run `20260513T140548647242Z`: elapsed `245.450s`, plan `3.133s`, `60` partitions searched, `1,080` placement targets, `1,080` topologies, rejection `replica_not_closer_to_critical_sink`.
  - Current run: elapsed `242.667s`, plan `15.551s`, `2` partitions searched, `24` placement targets, `24` topologies, rejection `replica_not_closer_to_critical_sink`.
  - Candidate explosion is fixed, but index-build overhead now dominates this small LUT search.

## Validity Assessment
- Safety philosophy is preserved:
  - No rejected candidate was promoted.
  - No mutation occurred, so certificate/equivalence validation was not entered.
  - Candidate JSONs still mark `equivalence_required=true`, `equivalence_mode=RECIPE_CERTIFICATE`, and `equivalence_outcome=NOT_RUN`.
  - `vtr` TimingModel evidence remains a planner-only rejection reason, not signoff truth.
- All rejections are artifact-backed:
  - rosetta rejected through exact source/sink/boundary evidence, dominated by `unrecoverable_source_net_sinks` with 20 target-independent boundary-precheck rejects also present.
  - vtr rejected before mutation through approximate TimingModel pruning after bounded candidate generation.
  - ispd rejected before mutation through geometry/scoring evidence that replicas were not closer to the moved critical sink.

## Cleanup
- Deleted generated DCP binaries:
  - current run `official_output.dcp` files for rosetta, vtr, and ispd.
  - current run `_work/.../scratch/working_best_0.dcp` files for rosetta, vtr, and ispd.
- Verified no `.dcp`, `.edf`, or `.edif` files remain under the three current successful run IDs.

## Verification
- First sandbox run for each benchmark failed before Vivado startup with the known `load_features` issue:
  - rosetta failed run: `20260513T185901710183Z`
  - vtr failed run: `20260513T190026898476Z`
  - ispd failed run: `20260513T190249471560Z`
- Outside-sandbox reruns succeeded for all three benchmarks.
- Unit slice:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q`
  - Passed: `183 passed, 61 subtests passed`

## Open Risks
- The candidate explosion is gone, so top-N geometry heap pruning is not justified by these artifacts.
- `vtr` and `ispd` still rebuild large LUT placement indexes for repeated source entries. The next runtime seam should cache/reuse `LutPlacementTargetIndex` per source within the planning pass, with diagnostics showing index build calls closer to unique viable source count instead of boundary-precheck/source-entry count.
- End-to-end elapsed time remains dominated by Vivado startup/open/timing on some designs, so plan-time improvements may not move total elapsed unless the candidate reaches mutation/signoff or multiple iterations are enabled.

## Next Small Task
- Add a per-planning-pass placement-index cache keyed by source LUT identity and `only_use_empty_sites`, then rerun `vtr_mcml` and `ispd16_example2` to confirm `lut_placement_index_build_calls` collapses from `120/40` toward unique viable source count.

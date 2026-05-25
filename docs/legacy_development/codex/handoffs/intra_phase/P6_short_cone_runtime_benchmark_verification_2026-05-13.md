# P6 short-cone runtime benchmark verification handoff

## Scope Completed
- Started from clean checkpoint `1ef7586` (`Prune definite short-cone sources before discovery`).
- Re-ran the requested unit/source slice and forced `short_cone_replication_v1` runtime benchmarks after the planning-pass caches, depth-bounded discovery, instrumentation, and pre-cone pruning seams.
- The first sandboxed `logicnets_jscl_2025.1` benchmark attempt hit the known Vivado startup `load_features` failure before DCP open; the benchmark was rerun outside the sandbox.
- Regenerated final benchmark artifacts after cleanup removed analysis artifacts, then cleaned only generated `.dcp`/`.edf` binaries from the regenerated output/work roots while preserving JSON/MD/candidate/certificate/equivalence evidence.

## Verification
- Unit/source tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Passed: `188 passed, 61 subtests passed`
- Forced short-cone promotion smoke:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm short_cone_replication_v1 --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
  - Final run ID: `20260513T203643142855Z`
  - Result: `PROMOTED`, elapsed `198.929s`, plan `4.496396s`, apply `6.777497s`, Vivado opens `2`, RW reloads `2`.
  - Fast gate: route OK, hold OK with `hold_wns_ns=0.077`, pulse width OK.
  - Equivalence: `PASS`, `RECIPE_CERTIFICATE`, `certificate_validation_status=p6_clustered_replication_valid`, `failure_reason_code=recipe_certificate_match`.
  - Contest delta: fmax `403.551251 -> 404.530744 MHz`, WNS `-0.978 -> -0.972 ns`.
- Optional short-cone rejection smoke:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm short_cone_replication_v1 --filter rosetta --max-dcps 1 --compile-worker always`
  - Final run ID: `20260513T204022453844Z`
  - Result: `REJECTED` before mutation, elapsed `42.898s`, plan `0.762414s`, no apply.
  - Rejection: `short_cone_discovery_failed` with exact control-like boundary evidence; no generic `no_contest_fmax_gain`.

## Runtime Evidence
- `logicnets_jscl_2025.1` search summary:
  - `sources_searched=2`, `cones_discovered=8`, `partitions_evaluated=8`
  - `candidate_topologies_evaluated=192`, `candidate_topologies_accepted=96`, `candidate_topologies_rejected=96`
  - `placements_evaluated=192`, `short_cone_placement_search_calls=8`, `short_cone_placement_search_ms=109.1605`
  - `short_cone_boundary_evidence_calls=192`, `short_cone_boundary_evidence_ms=141.8449`
  - `short_cone_discovery_calls=2`, `short_cone_unique_discovery_keys=2`, `short_cone_discovery_cache_hits=6`, `short_cone_discovery_cache_misses=2`, `short_cone_discovery_ms=3.7513`
  - `sink_recovery_calls=11`, `sink_recovery_cache_hits=49`, `sink_recovery_cache_misses=11`, `sink_recovery_ms=43.2869`
  - `short_cone_pre_cone_rejects=0`, `short_cone_discovery_rejects_by_depth=0`, `short_cone_discovery_rejects_by_cell_cap=0`
- `rosetta_3d-rendering_2025.1` search summary:
  - `sources_searched=1`, `cones_discovered=0`, `cones_rejected_by_discovery=20`
  - `candidate_topologies_evaluated=0`, `placements_evaluated=0`, `short_cone_boundary_evidence_calls=0`
  - `short_cone_discovery_calls=1`, `short_cone_unique_discovery_keys=1`, `short_cone_discovery_cache_hits=19`, `short_cone_discovery_cache_misses=1`, `short_cone_discovery_ms=4.4336`
  - `sink_recovery_calls=5`, `sink_recovery_cache_hits=95`, `sink_recovery_cache_misses=5`, `sink_recovery_ms=141.7697`
  - `short_cone_pre_cone_rejects=0`, `short_cone_placement_search_calls=0`, `short_cone_placement_search_ms=0.0`
- Direct baseline comparison:
  - Prior `logicnets_jscl_2025.1` promoted smoke `20260513T193436886554Z`: elapsed `207.859s`, plan `4.686368s`, apply `6.85682s`.
  - Current promoted smoke `20260513T203643142855Z`: elapsed `198.929s`, plan `4.496396s`, apply `6.777497s`.
  - Outcome family is unchanged and slightly faster end-to-end; the new counters show the runtime sink is placement search plus boundary evidence for viable cones, while cache hits remove repeated sink/cone discovery work.
- Older `vtr_mcml_2025.1` timelines `20260513T174627427119Z` and `20260513T174903280990Z` remain broad rejection-context only: both rejected at `short_cone_discovery_failed` with plan durations around `6.665s` and `7.237s`, but they predate these diagnostics and are a different design.

## Important Artifacts
- `logicnets_jscl_2025.1`:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260513T203643142855Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260513T203643142855Z.md`
  - `tools/phase6/outputs/20260513T203643142855Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
  - `tools/phase6/outputs/20260513T203643142855Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.json`
  - `tools/phase6/outputs/20260513T203643142855Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - `tools/phase6/outputs/20260513T203643142855Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
  - `tools/phase6/outputs/20260513T203643142855Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/runs/logicnets_jscl_2025.1/20260513T203643142855Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.candidate.json`
  - `tools/phase6/outputs/20260513T203643142855Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/runs/logicnets_jscl_2025.1/20260513T203643142855Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
  - `tools/phase6/outputs/20260513T203643142855Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/equivalence/logicnets_jscl_2025.1/20260513T203643142855Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.equivalence.json`
- `rosetta_3d-rendering_2025.1`:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260513T204022453844Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260513T204022453844Z.md`
  - `tools/phase6/outputs/20260513T204022453844Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
  - `tools/phase6/outputs/20260513T204022453844Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.json`
  - `tools/phase6/outputs/20260513T204022453844Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - `tools/phase6/outputs/20260513T204022453844Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/artifacts/runs/rosetta_3d-rendering_2025.1/20260513T204022453844Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.candidate.json`

## Cleanup
- Removed generated `.dcp`/`.edf` binaries from:
  - `tools/phase6/outputs/20260513T203643142855Z`
  - `tools/phase6/outputs/20260513T204022453844Z`
  - `tools/phase6/_work/20260513T203643142855Z`
  - `tools/phase6/_work/20260513T204022453844Z`
- Verified no `.dcp`/`.edf` files remain under the regenerated output roots.
- Kept JSON, Markdown, candidate, certificate, equivalence, and regression artifacts.

## Open Risks
- The viable `logicnets_jscl` cone still spends most measured planner time in placement search and boundary evidence (`~251ms` combined) rather than discovery (`~4ms`) or sink recovery (`~43ms`), so future runtime work should target short-cone placement/boundary evidence reuse or bounded placement alternatives before broader pruning.
- `short_cone_pre_cone_rejects=0` in both smokes; this means the conservative pre-cone classifier did not alter these outcomes. That is behavior-preserving, but more reset/state-heavy designs are needed to quantify its runtime benefit.

## Next Small Task
- Add a short-cone placement-target index or boundary-base-evidence reuse only if future artifacts show large placement/boundary evidence cost on viable cones; do not broaden pre-cone pruning without matching full-classifier evidence.

# P6 Lazy Placement Target Index Cache - 2026-05-15

## Scope

Implemented Prompt 17: planner-wide lazy placement target index caching for clustered-replication FF/LUT placement search.

This is a runtime/evidence seam only. It does not change placement legality, candidate scoring, TimingModel budgets, Vivado attempts, certificates, equivalence, route, hold, pulse, or promotion gates. Equivalent-driver sandbox policy is unchanged.

## Code Changes

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
  - Added planning-pass-scoped `PlacementTargetIndexCache` using a ThreadLocal started and ended by the planner.
  - Cached FF/LUT placement indexes by a conservative key containing design identity, tactic, `only_use_empty_sites`, source primitive/BEL/site family, source pin mappings, connected boundary/control-net digest, and compatible placement digest.
  - Cache misses build source-independent indexes so later compatible sources can reuse them; lookup still excludes the current source site.
  - Miss-time target/bucket accounting excludes the current source site to preserve the prior diagnostic shape.
  - Added cache evidence fields: policy, hits, misses, key count, saved build count, actual build calls/ms, and per-tactic hit/miss maps.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Starts/ends the placement index cache for one immutable planning pass.
  - Emits `placement_index_cache_summary` and flat cache counters into plan, tactic, and runtime summaries.
  - Counts actual index builds from cache misses, not cache accesses.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
  - Records FF placement index access through the cached-index metadata.

- `tests/unit/test_worker_feature_source.py`
  - Added source-contract coverage for cache scope, conservative key fields, source-site exclusion, FF/LUT cache paths, and emitted evidence.

- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
  - Documented the new runtime-only placement index cache interface and verification evidence.

## Verification

Unit/source tests:

```text
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q
216 passed, 63 subtests passed
```

Direct Java compile:

```text
javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main java/rw_worker/src/main/java/**/*.java
passed
```

The sandboxed compile path still raises the known Windows `AccessDeniedException` on the RapidWright jar; direct compile outside the sandbox passed.

## Focused Smokes

### ispd16_example2_2025.1 forced FF

- Run: `20260515T173225174034Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter ispd16_example2_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T173225174034Z/ispd16_example2_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260515T173225174034Z/ispd16_example2_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted FF-driver fanout, `+0.383732 MHz`, equivalence PASS, route/hold/pulse clean.
- Vivado opens/RW reloads: 2/2.
- Cache evidence: `placement_index_cache_misses=1`, `placement_index_cache_hits=0`, `placement_index_cache_key_count=1`. This run has one FF source signature, so no reuse is expected.

### rosetta_digit-recognition_2025.1 mixed

- Run: `20260515T174536769485Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter rosetta_digit-recognition_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T174536769485Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260515T174536769485Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: same structured no-promotion path as baseline: candidate applied, route/hold/pulse clean, then rejected by `route_repair_changed_criticality_unfavorably` with `-13.365688 MHz`; equivalence was not run because timing regressed before the equivalence gate.
- Vivado opens/RW reloads: 3/2.
- Cache evidence: `placement_index_cache_hits=2`, `placement_index_cache_misses=3`, `placement_index_cache_key_count=3`, `placement_index_cache_saved_build_count=2`.
- Runtime comparison against baseline `20260515T161616228319Z`:
  - baseline LUT index builds: `4`, target count `1474148`, build ms `53270.9525`
  - final run LUT index builds: `2`, target count `737074`, build ms `27870.3236`
  - selected LUT source/target stayed the same: `grp_DigitRec_Pipeline_VITIS_LOOP_182_3_fu_822/ram_reg_uram_0_i_2`, `SLICE_X112Y9/B6LUT`.

### vtr_mcml_2025.1 forced FF canary

- Run: `20260515T174956793869Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T174956793869Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260515T174956793869Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted FF-driver fanout, `+0.155375 MHz`, equivalence PASS, route/hold/pulse clean.
- Vivado opens/RW reloads: 2/2.
- Cache evidence: one FF miss and zero hits, as expected for the forced single-source canary.
- Effective FF target accounting matches the prior forced canary shape: `placement_index_target_count=757787`, `placement_targets_considered=788144`, `placement_targets_legal=757787`.

## Notes

- Single-source FF runs do not benefit from this cache, but now emit explicit miss/no-reuse evidence.
- The cache produced the intended runtime improvement on the LUT-heavy `rosetta_digit-recognition_2025.1` smoke by reusing compatible LUT placement indexes.
- The selected candidates and outcomes remained equivalent to the relevant baselines/canaries.
- The unrelated pre-existing worktree change in `docs/codex/phase_briefs/P7_detour_move.md` was not touched.

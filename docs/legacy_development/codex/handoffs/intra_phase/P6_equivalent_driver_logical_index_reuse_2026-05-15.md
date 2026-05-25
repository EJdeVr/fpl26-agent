# P6 Equivalent-Driver LogicalNetIndex Reuse - 2026-05-15

## Scope

Implemented Prompt 21: reuse planning-pass logical connectivity indexing when building equivalent-driver structural keys.

This is a runtime-only seam. It does not change equivalent-driver structural equivalence semantics, candidate ranking, one-sandbox pruning policy, TimingModel budgets, Vivado attempts, certificates, equivalence, route, hold, pulse, or promotion gates.

## Code Changes

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/LogicalNetIndex.java`
  - Added a planning-pass pin-net cache for `cell/logical pin -> connected net`.
  - Added supported-LUT helpers:
    - `supportedLutInputNetByPin(...)`
    - `supportedLutOutputNetName(...)`
    - `supportedLutOutputPinName(...)`
    - `equivalentDriverStructuralKey(...)`
  - Added diagnostic summary fields:
    - `logical_connectivity_cache_policy`
    - `logical_connectivity_cache_hits`
    - `logical_connectivity_cache_misses`
    - `equivalent_driver_structural_key_cache_policy`
    - `equivalent_driver_structural_key_cache_hits`
    - `equivalent_driver_structural_key_cache_misses`
  - Cached only proven non-null pin-net facts. Null lookup results are not stored in a large key set, avoiding evidence-bookkeeping overhead.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverRewire.java`
  - Added `buildEquivalentDriverIndex(Design, LogicalNetIndex)`.
  - `EquivalentDriverIndex.build(...)` now uses the supplied `LogicalNetIndex` for LUT structural keys and output nets.
  - `candidatesFor(...)` uses the same indexed structural key path for the source cell.
  - The strict apply/certificate proof path still uses `equivalentStructuralProof(...)` with exact LUT type, INIT, and full connected input-net map.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Passes the existing planning-pass `LogicalNetIndex` into `EquivalentDriverIndexLazyCache`.
  - Emits the logical connectivity and structural-key cache counters in `equivalent_driver_index_summary` and flat summary fields.

- `tests/unit/test_worker_feature_source.py`
  - Added source coverage for LogicalNetIndex reuse, cache evidence, and preservation of strict equivalent-driver proof semantics.

- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
  - Documented the runtime-only connectivity cache contract and benchmark evidence.

## Verification

Unit/source tests:

```text
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q
190 passed, 47 subtests passed
```

Direct Java compile:

```text
javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main java/rw_worker/src/main/java/**/*.java
passed outside sandbox after the known Windows RapidWright jar AccessDenied issue
```

## Focused Smoke

### rosetta_3d-rendering_2025.1 forced equivalent-driver

- Final run: `20260515T190405410975Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T190405410975Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260515T190405410975Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan: `tools/phase6/outputs/20260515T190405410975Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: same clean forced equivalent-driver rejection as baseline, `equivalent_driver_post_rewire_sandbox_regression`.
- Same sandboxed source/net as baseline `20260515T184955215305Z`:
  - source cell `grp_zculling_fu_2040/grp_zculling_Pipeline_ZCULLING_fu_1074/ram_reg_0_255_0_0_i_11`
  - source net `grp_zculling_fu_2040/grp_zculling_Pipeline_ZCULLING_fu_1074/p_512_in`
  - worst moved sink `grp_zculling_fu_2040/grp_zculling_Pipeline_ZCULLING_fu_1074/ram_reg_0_255_0_0_i_2__186/I2`
- Sandbox behavior:
  - one checked sandbox candidate
  - sandbox candidate rank `1`
  - sandbox status `complete`
  - effective sandbox benefit `-55.0ps`
  - prune reason `equivalent_driver_post_rewire_sandbox_regression`
- Runtime/evidence:
  - candidate-key count unchanged: `4718`
  - `equivalent_driver_index_build_ms`: `147.0752ms -> 95.1589ms`
  - `rw_clustered_replication_plan`: `4.807s -> 4.894s` versus baseline, within run noise while index build itself improved
  - total elapsed: `49.775s -> 49.520s`
  - emitted `logical_connectivity_cache_hits=25390`
  - emitted `logical_connectivity_cache_misses=1309433`
  - emitted `equivalent_driver_structural_key_cache_hits=1`
  - emitted `equivalent_driver_structural_key_cache_misses=4891`
  - Vivado opens/RW reloads unchanged: `1/1`

An intermediate run `20260515T190155357731Z` preserved behavior and showed index-build improvement, but the first cache implementation tracked all null pin probes in a large key set and regressed planner time. That implementation was not kept; the final version caches only non-null facts.

## Notes

- The cache is planning-pass-only and must be discarded before topology mutation or checkpoint reload.
- Missing cache entries fall back to strict RapidWright pin-net lookup.
- The existing `equivalentStructuralProof(...)` remains the functional proof for apply/certificate acceptance.
- The unrelated pre-existing worktree change in `docs/codex/phase_briefs/P7_detour_move.md` was not touched.

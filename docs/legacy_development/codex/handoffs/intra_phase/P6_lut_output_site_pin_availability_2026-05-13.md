# P6 LUT Output Site-Pin Availability Handoff - 2026-05-13

## Scope Completed
- Audited the short-cone LUT output-net bug family after the earlier `logicnets_jscl_2025.1` failure:
  `post_apply_replica_q_net_mismatch: short-cone root output connect failed ... Index 4 out of bounds for length 4`.
- Confirmed current short-cone apply no longer creates output/internal nets below cloned primitive leaf cells and now uses `LutCellReplication.siblingLogicalNetName(...)` plus `LutCellReplication.connectLutOutputPin(...)` for root and internal LUT-driven nets.
- Fixed the related LUT-family late-apply hazard: placement can now reject a target when the mapped LUT output BEL pin's site wire or connected site pin is already occupied by another net.
- Kept FF placement behavior on the existing generic placement helper.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
  - Added `lutOutputSitePinAvailable(...)`.
  - LUT placement paths now filter occupied output site wires/pins:
    `LutPlacementTargetIndex`, LUT non-indexed fallback helpers, LUT empty-target fallback, and short-cone cone placement.
  - FF placement fallback remains generic and does not call LUT output-site filtering.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplication.java`
  - Revalidates LUT output site-pin availability before clone creation.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplication.java`
  - Revalidates LUT output site-pin availability in the pre-mutation placement precondition and in the apply loop.
- `tests/unit/test_worker_feature_source.py`
  - Added source-level regression coverage for LUT-only output site-pin filtering and apply/precondition ordering.
- `docs/api_refs/rapidwright/method_cards/physical_cells_and_nets.md`
  - Recorded RapidWright APIs used for pin mapping and site-wire/site-pin occupancy.
- `docs/api_refs/rapidwright/device_model.md`
  - Recorded `BEL.getPin(...)` and `BELPin` site-wire/site-pin helpers.
- `docs/codex/test_inventory.md`
  - Added the test and benchmark evidence for this seam.

## Verification Run
- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - `88 passed, 6 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - `189 passed, 61 subtests passed`
- Java worker compile:
  - `javac` via the existing RapidWright standalone-jar helper compiled the worker sources successfully.
  - Repo-root `.\gradlew` is still unavailable, and `tools/phase0/gradle.ps1` still points at a missing local Gradle install.

## Benchmark Evidence
- Initial sandboxed Vivado startups hit the known pre-start `load_features` failure and were rerun outside the sandbox.
- LUT smoke:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm lut_cell_replication_v1 --filter vtr_mcml --max-dcps 1 --compile-worker always`
  - Final successful rerun ID: `20260513T211201878045Z`
  - Outcome: benchmark succeeded, one candidate, no promotion.
  - Plan rejected before mutation with `rw_timing_estimate_boundary_cost_exceeds_output_savings`.
  - Active counters included `lut_placement_search_mode=indexed_by_region`, `lut_placement_index_target_count=46104040`, `lut_placement_index_regions=3600`, `lut_candidate_topologies_evaluated=24`, `lut_candidate_topologies_budget_capped=320`, `lut_source_fact_cache_hits=418`, `lut_source_fact_cache_misses=22`.
- Short-cone smoke:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm short_cone_replication_v1 --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
  - Final successful rerun ID: `20260513T211409362731Z`
  - Outcome: promoted one `short_cone_replication_v1` candidate.
  - Route/hold/pulse fast gate clean, equivalence outcome `PASS`, certificate kind `clustered_replication_v1`, replication type `short_cone_replication_v1`.
  - Contest-clock evidence: Fmax `403.551251 -> 404.530744 MHz`, WNS `-0.978 -> -0.972 ns`.
  - Runtime counters included `short_cone_discovery_cache_hits=6`, `short_cone_discovery_cache_misses=2`, `short_cone_placement_search_ms=112.8532`, `short_cone_boundary_evidence_ms=156.2413`.
- Exact failure-string audit:
  - No occurrences in the new successful runs of `Index 4 out of bounds`, `post_apply_replica_q_net_mismatch`, `root output connect failed`, or `replica output site pin is already connected`.

## Cleanup
- Removed generated `.dcp`/`.edf` binaries from the two successful benchmark output/work roots after analysis.
- Kept JSON/MD/candidate/certificate/equivalence artifacts.

## Open Risks / Next Small Task
- The historical LUT output-site-pin mismatch was fixed by filtering/revalidation, but the new `vtr_mcml` smoke did not reach LUT apply because TimingModel pruning rejected before mutation. A future focused real-DCP harness that forces apply on a controlled occupied-output-site-pin target would provide behavior-level proof beyond source assertions.
- The LUT runtime evidence still shows very large repeated index builds for some repeated source entries. The next runtime seam should cache/reuse `LutPlacementTargetIndex` per source within the planning pass, as noted by the previous LUT runtime benchmark handoff.

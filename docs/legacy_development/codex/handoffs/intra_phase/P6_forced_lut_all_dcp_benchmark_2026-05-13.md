# P6 Forced LUT Seven-DCP Benchmark Handoff - 2026-05-13

## Scope Completed
- Ran `lut_cell_replication_v1` under `replicate.clustered.medium` one DCP at a time on:
  `logicnets_jscl_2025.1`, `amd_mini-isp_2025.1`, `vtr_mcml_2025.1`, `ispd16_example2_2025.1`,
  `rosetta_digit-recognition_2025.1`, `rosetta_3d-rendering_2025.1`, and `boom_soc_2025.1`.
- Fixed one real bug exposed during the run: LUT placement could select a BEL that did not support every copied source LUT physical pin mapping.
  `rosetta_digit-recognition_2025.1` originally applied a source with an `A6` mapping onto `E5LUT` and failed with
  `Cannot add pin mapping for BELPin 'A6' on BEL E5LUT`.
- Added planner/apply legality checks so LUT placement targets must support copied source physical pin mappings before selection and before mutation.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
  - Added `lutBelSupportsSourcePinMappings(...)` and `sourcePhysicalPinMappingNames(...)`.
  - LUT indexed, non-indexed, and fallback target paths now reject BELs missing source physical pins.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplication.java`
  - Revalidates pin-mapping support before clone creation.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplication.java`
  - Revalidates pin-mapping support for cloned cone LUTs before mutation.
- `tests/unit/test_worker_feature_source.py`
  - Added source assertions for the pin-mapping support guard and FF path isolation.
- `docs/codex/test_inventory.md`
  - Added benchmark and bug-fix evidence.

## Verification
- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - `88 passed, 6 subtests passed`
- Java worker compile via existing `javac`/RapidWright standalone-jar helper:
  - compile returned `0`
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - `189 passed, 61 subtests passed`

## Final Benchmark Matrix
All commands used:

`python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm lut_cell_replication_v1 --filter <benchmark> --max-dcps 1 --compile-worker always`

| Benchmark | Final Run ID | Outcome | Evidence |
|---|---:|---|---|
| `logicnets_jscl_2025.1` | `20260513T214009878939Z` | rejected before mutation | `unrecoverable_source_net_sinks`; plan artifact has rejected counts: `selected_moved_group_too_small_to_matter=24`, `unrecoverable_source_net_sinks=52`, `unsupported_replication_driver=60`; fast gate route/hold/pulse clean. |
| `amd_mini-isp_2025.1` | `20260513T214106131484Z` | rejected before mutation | `pre_apply_lut_valid_protocol_source`; plan artifact has `pre_apply_lut_valid_protocol_source=84`, `pre_apply_lut_control_source=20`; placement/scoring skipped after pre-apply source rejection; fast gate clean. |
| `vtr_mcml_2025.1` | `20260513T214155161514Z` | rejected before mutation | `rw_timing_estimate_boundary_cost_exceeds_output_savings`; LUT budget/index evidence active: `lut_candidate_topologies_evaluated=24`, `lut_candidate_topologies_budget_capped=320`, `lut_source_fact_cache_hits=418`; fast gate clean. |
| `ispd16_example2_2025.1` | `20260513T214421538397Z` | rejected before mutation | `replica_not_closer_to_critical_sink`; plan artifact has `replica_not_closer_to_critical_sink=24`, `lut_candidate_topologies_evaluated=24`, `lut_candidate_topologies_budget_capped=60`; fast gate clean. |
| `rosetta_digit-recognition_2025.1` | `20260513T213715349285Z` | rejected after apply and route repair | Apply status `ok`; selected target `SLICE_X112Y9/A6LUT`; certificate artifact written for `lut_cell_replication_v1`; candidate rejected as `route_repair_changed_criticality_unfavorably`; fast gate route/hold/pulse clean. |
| `rosetta_3d-rendering_2025.1` | `20260513T214816014771Z` | rejected before mutation | `unrecoverable_source_net_sinks`; plan artifact also shows target-independent boundary evidence `lut_input_boundary_control_like=20`; placement/scoring skipped; fast gate clean. |
| `boom_soc_2025.1` | `20260513T214914021493Z` | rejected before mutation | `pre_apply_lut_reset_or_clock_like_source`; plan artifact has `pre_apply_lut_reset_or_clock_like_source=540`; placement/scoring skipped; fast gate clean. |

## Cleanup
- Removed generated `.dcp`/`.edf` binaries from all run output/work roots created during this task.
- Kept JSON, MD, candidate, plan/apply, and certificate artifacts.
- Final artifact string audit found no occurrences in the final seven run roots of:
  `Cannot add pin mapping`, `BELPin 'A6'`, `replication_apply_failed`, `post_apply_replica_q_net_mismatch`, or `Index 4 out of bounds`.

## Open Risks / Next Small Task
- No unsafe promotion occurred; all final outcomes are either pre-mutation exact rejections or an apply-clean, certificate-backed route-repair rejection.
- LUT runtime remains dominated by repeated placement-index builds on large cases such as `vtr_mcml` and `ispd16_example2`; the next bounded runtime seam is still per-source reuse of `LutPlacementTargetIndex` inside one planning pass.

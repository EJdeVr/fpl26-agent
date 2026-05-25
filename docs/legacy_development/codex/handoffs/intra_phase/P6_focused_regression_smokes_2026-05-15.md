# P6 Focused Regression Smokes Handoff

## Context
- Started from clean git status at `8ed2a01` (`Normalize clustered replication ranker units`).
- Inspected the latest P6 handoffs for BEL-local placement quality, equivalent-driver sandbox confidence, diverse TimingModel allocation, FF local timing rank, strict geometric load relief, soft name-only classifier suspicion, occupied-site BEL legality, and ranker/config cleanup.
- Inspected the latest pre-smoke artifacts for `vtr_mcml_2025.1`, `rosetta_3d-rendering_2025.1`, `rosetta_digit-recognition_2025.1`, and `logicnets_jscl_2025.1`, including timelines, plan/apply JSON, replication certificates, and equivalence JSON where present.

## Fixes From Smoke Regressions
- The first forced-FF vtr smoke exposed a real planner regression: FDRE reset/set logical controls without explicit physical mappings fell back to literal `R`/`S`, while slice FF target BELs expose the shared physical control pin as `SR`. `PlacementSearch` now canonicalizes FF logical control pins to target-BEL physical pins (`C/CLK -> CLK`, reset/set variants -> `SR`) before BEL/site-wire/control-set legality proof.
- The rerun then exposed a worker OOM while building all-device occupied-site placement indexes. FF/LUT placement indexes now retain compact rank-only evidence and refresh full BEL-local proof only for returned target alternatives. This preserves evidence in selected plans without retaining full proof maps for every indexed BEL.
- Added source coverage for both fixes in `tests/unit/test_worker_feature_source.py`.

## Verification
- Unit/source slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py -q`
  - Result: `214 passed, 63 subtests passed`.
- Direct Java compile:
  - Discovered RapidWright jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled `java/rw_worker/src/main/java/**/*.java` to `java/rw_worker/build/classes/java/main` with direct `javac`.
  - Result: passed cleanly outside sandbox.

## Focused Smokes
- Forced FF, `vtr_mcml_2025.1`
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T001624419433Z.json`
  - Timeline: `tools/phase6/outputs/20260515T001624419433Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan/apply: `logs/rw_clustered_replication_plan_0001.json`, `logs/rw_clustered_replication_apply_0001.json`
  - Certificate/equivalence: `artifacts/runs/vtr_mcml_2025.1/20260515T001624419433Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`, `artifacts/equivalence/vtr_mcml_2025.1/20260515T001624419433Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.equivalence.json`
  - Result: promoted, Fmax `62.247121 -> 62.402496 MHz` (`+0.155375 MHz`), WNS `-14.527 -> -14.487 ns`, equivalence PASS.
  - Evidence: selected `ff_driver_fanout_replication_v1`, ranker `normalized_timing_benefit_with_confidence_tiebreak_v3`, timing allocation `diversity_global_tactic_source_fill_v1`, target `SLICE_X58Y87/AFF`, `occupied_site_free_bel_site_wires_legal`, BEL free, required site wires/control set compatible.

- Forced equivalent-driver, `rosetta_3d-rendering_2025.1`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T002659606861Z.json`
  - Timeline: `tools/phase6/outputs/20260515T002659606861Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan: `logs/rw_clustered_replication_plan_0001.json`
  - Result: clean rejected, `equivalent_driver_post_rewire_sandbox_regression`; no apply/certificate/equivalence.
  - Sandbox evidence: confidence `complete`, effective benefit `-55.0 ps`, worst moved-sink regression `55.0 ps`, selected unrouted pins `12 -> 0`, route status `partial_repair_run`, affected nets present with sink/PIP evidence.

- Forced equivalent-driver, `rosetta_digit-recognition_2025.1`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T002803325893Z.json`
  - Timeline: `tools/phase6/outputs/20260515T002803325893Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan: `logs/rw_clustered_replication_plan_0001.json`
  - Result: clean rejected, `equivalent_driver_post_rewire_sandbox_regression`; no apply/certificate/equivalence.
  - Sandbox evidence: confidence `complete`, effective benefit `-924.5 ps`, worst moved-sink regression `924.5 ps`, selected unrouted pins `16 -> 0`, route status `partial_repair_run`, affected nets present with sink/PIP evidence.

- Mixed mode, `logicnets_jscl_2025.1`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T002911944780Z.json`
  - Timeline: `tools/phase6/outputs/20260515T002911944780Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan/apply: `logs/rw_clustered_replication_plan_0001.json`, `logs/rw_clustered_replication_apply_0001.json`
  - Certificate: `artifacts/runs/logicnets_jscl_2025.1/20260515T002911944780Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
  - Result: valid rejected after apply/repair, `clean_short_cone_topology_no_fmax_gain_after_repair`; fast gate passed, contest Fmax unchanged `403.551251 -> 403.551251 MHz`, equivalence not run because there was no gain.
  - Evidence: selected `short_cone_replication_v1`, critical sink moved, timing allocation `diversity_global_tactic_source_fill_v1`, requested per tactic `{lut_cell_replication_v1: 1, short_cone_replication_v1: 11}`, skipped duplicate source/scope count `294`, selected timing ranks `[1,2,13,141,3,4,5,6,7,8,9,10]`, target `SLICE_X39Y278/G6LUT`, `occupied_site_free_bel_site_wires_legal`.

## Notes
- Did not run all seven DCPs.
- Diagnostic failed runs before fixes:
  - `20260514T235326546748Z` forced FF vtr rejected with no legal FF placement target due the `R`/`SR` control-pin proof bug.
  - `20260515T000824523970Z` forced FF vtr hit worker `OutOfMemoryError` while retaining full placement-index evidence.
- The final rosetta rejections are structured planner confidence failures, not infrastructure failures.
- The final logicnets rejection is Vivado contest-clock no-gain after clean topology/apply/repair/fast-gate evidence, not a crash or missing artifact.
- No route, hold, pulse, equivalence, certificate, or Vivado promotion gate was weakened.

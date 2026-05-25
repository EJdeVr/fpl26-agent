# P6 Timing Estimate No-Mutation Regression Fix - 2026-05-13

## Scope
- Fixed an FF clustered-replication regression where RapidWright timing-estimate planning polluted the live design before apply.
- Root cause: `TimingEstimateService` synthesized hypothetical replica `SitePinInst`s on design-owned `SiteInst`s and called `setNet(...)`, leaving the planned FF replica Q site pin connected to the original source Q net before `FfControlledCloneApplier` ran.
- The failing smoke was not a valid optimization success: `vtr_mcml_2025.1` selected the same FF source/target as the older promoted run, but apply failed with `replica Q site pin is already connected to net`.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateService.java`
  - Uses detached timing-only `SiteInst`s for hypothetical replica output and boundary input pins.
  - Refuses to synthesize timing pins on any design-attached `SiteInst`.
- `src/fpl26_agent/utils/json_io.py`
  - Retries transient `PermissionError` during atomic JSON replace, fixing a late Windows timeline-artifact flush race observed after a successful promotion.
- `tests/unit/test_worker_feature_source.py`
  - Source regression for detached timing-only site/pin synthesis.
- `tests/unit/test_json_io.py`
  - Unit regression for transient atomic-replace permission retry.
- `docs/codex/dependency_map.md`, `docs/codex/interface_inventory.md`, `docs/codex/repo_map.md`, `docs/codex/test_inventory.md`
  - Record no-mutation timing-estimate and artifact-retry contracts.

## Validation
- Requested Gradle command:
  - `.\gradlew -p java\rw_worker compileJava`
  - Result: failed because this checkout has no repo-root `gradlew`.
- Worker `javac` compile:
  - `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/timing_estimate_no_mutation_compile/rw_worker_classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"`
  - Result: passed.
- Unit/source slice:
  - `python -m pytest tests/unit/test_json_io.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q`
  - Result: `126 passed, 43 subtests passed`.

## Benchmark Smoke
- Sandbox Vivado still fails to start with the known `load_features` user-app error.
- Outside-sandbox forced FF smoke:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml --max-dcps 1 --compile-worker always`
  - Final result artifact: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T121249980842Z.json`.
  - Scenario summary: `Status: succeeded`, `Candidates: 1`, `Promoted: 1`, delta Fmax `+0.155375 MHz`.
  - Plan/apply check: source `u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q_reg[16]`, target `SLICE_X57Y81/AFF`, `rw_timing_model_status=incomplete`, `apply_status=ok`, certificate/equivalence passed.

## Cleanup
- Removed generated `.dcp`/`.edf` binaries from the final smoke output directory.
- JSON, markdown, plan/apply, candidate, equivalence, and certificate artifacts were kept.

## Notes
- The timing estimate remains comparative planner evidence only. It is still not Vivado signoff, certificate proof, route legality proof, hold/pulse evidence, or Fmax/WNS truth.
- Incomplete timing estimates remain eligible and are not pruned by timing alone.

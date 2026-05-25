# P6 Structural Config Contract Cleanup Handoff

## Scope

Prompt 5 removed the public clustered-replication TimingModel/rank-policy config contract and replaced the ED-only sandbox public key with minimal generic clustered sandbox budget keys. This is a contract cleanup for the structural-ranker path from Prompts 1-4: old ranking knobs are no longer accepted as action params, are not emitted by presets, and do not appear in the benchmark plan JSON roots.

## Changed Files

- `configs/action_presets.yaml`
  - Removed old ranking/ED-only sandbox keys from small and medium clustered presets.
  - Added `clustered_sandbox_enabled=false`, `clustered_sandbox_worker_count=1`, `clustered_sandbox_global_candidate_cap=8`, `clustered_sandbox_close_relief_ratio=0.90`, and `clustered_sandbox_safer_destination_relief_ratio=0.75`.
- `src/fpl26_agent/recipes/clustered_replication.py`
  - Removed normalization/dataclass/cap support for `timing_estimate_max_candidates`, `timing_estimate_use_for_ranking`, cross-tactic rank penalties, and `equivalent_driver_post_rewire_sandbox_enabled`.
  - Added generic sandbox budget fields and hard-cap tags for worker count/global candidate cap.
  - Keeps TimingModel fields only for pruning/diagnostics.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Updated allowed action params and request validation to reject old keys and validate the generic sandbox budget/ratio fields.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Updated `ReplicationActionParams` parse/emit/validation and planner contract evidence for new sandbox fields.
  - Removed the action-param-controlled ED-only sandbox switch; the old CLI override now fails closed.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/FinalConsiderationSetBuilder.java`
  - Reads generic sandbox budget policy from candidate evidence and applies the global consideration cap/ratios.
- FF/LUT/short-cone scoring/planner files
  - Stopped emitting old rank-policy config fields in active tactic evidence; new sandbox budget fields are logged as consideration-set policy.
- `schemas/replication_certificate.schema.json`
  - Updated selected planner cap schema to the new public action-param contract.
- `tools/phase6/run_recipe_portfolio_benchmark.py`
  - `--disable-equivalent-driver-sandbox` is now obsolete and fails closed instead of silently mapping to a removed config key.
- Tests and fixtures under `tests/`
  - Updated action preset, clustered replication, RW worker client, benchmark tool, replication certificate, integration contract, and worker source assertions.
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
  - Updated repo memory to describe structural selection, pruning-only TimingModel config, and generic sandbox budget policy.

## Removed Public Config Keys

These keys are no longer accepted as aliases or compatibility shims:

- `timing_estimate_max_candidates`
- `timing_estimate_use_for_ranking`
- `cross_tactic_model_eligible_rank_penalty`
- `cross_tactic_changed_cell_rank_penalty`
- `cross_tactic_changed_net_rank_penalty`
- `cross_tactic_incomplete_timing_fallback_penalty`
- `equivalent_driver_post_rewire_sandbox_enabled`

## Added Public Config Keys

- `clustered_sandbox_enabled`
- `clustered_sandbox_worker_count`
- `clustered_sandbox_global_candidate_cap`
- `clustered_sandbox_close_relief_ratio`
- `clustered_sandbox_safer_destination_relief_ratio`

Defaults in the P6 small/medium presets: sandbox disabled, worker count `1`, global cap `8`, close relief ratio `0.90`, safer-destination relief ratio `0.75`.

## Verification Commands

Required unit slice after final docs cleanup:

```powershell
python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py tests/unit/test_rw_worker_client.py -q
```

Result: `193 passed, 65 subtests passed in 2.50s`.

Extra schema/benchmark-tool regression slice:

```powershell
python -m pytest tests/unit/test_replication_certificates.py tests/unit/test_phase6_benchmark_tool.py -q
```

Result: `57 passed, 30 subtests passed in 2.81s`.

Direct Java compile:

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"; $build = "java/rw_worker/build/classes/java/main"; New-Item -ItemType Directory -Force -Path $build | Out-Null; $sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }; javac -cp $jar -d $build $sources
```

Result: passed with no output when run outside the sandbox. The same command returned exit code `0` in the filesystem sandbox but printed the known Windows RapidWright jar-close `AccessDeniedException`; the clean outside-sandbox run is the compile evidence for this handoff.

## Benchmark Evidence

Both required benchmark commands were run outside the sandbox with `--compile-worker always`.

### `vtr_mcml_2025.1`

Command:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always
```

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T162404732015Z.json`
- Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T162404732015Z.md`
- Scenario summary: `tools/phase6/outputs/20260518T162404732015Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260518T162404732015Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Result: `succeeded`, candidate count `1`, promoted count `0`, elapsed `292.645s`. The candidate applied and was rejected by the Vivado/final gate with `route_repair_changed_criticality_unfavorably`, delta Fmax `-0.518726 MHz`; this is a valid no-promotion outcome, not infrastructure failure.

Scenario timing evidence: `rw_clustered_replication_plan=67.652s`, `rw_clustered_replication_apply=3.481s`, route repair called once, RW reloads `2`.

### `logicnets_jscl_2025.1`

Command:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always
```

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T162911659007Z.json`
- Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T162911659007Z.md`
- Scenario summary: `tools/phase6/outputs/20260518T162911659007Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260518T162911659007Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Result: `succeeded`, candidate count `1`, promoted count `1`, elapsed `162.340s`, equivalence `PASS`, delta Fmax `+0.979493 MHz`.

Scenario timing evidence: `rw_clustered_replication_plan=59.266s`, `rw_clustered_replication_apply=1.661s`, route repair called once, RW reloads `2`.

## Structured Evidence Checks

Old public ranking/ED-only sandbox keys were absent from both required benchmark plan JSON files:

```powershell
rg -n "timing_estimate_max_candidates|timing_estimate_use_for_ranking|cross_tactic_incomplete_timing_fallback_penalty|cross_tactic_model_eligible_rank_penalty|cross_tactic_changed_cell_rank_penalty|cross_tactic_changed_net_rank_penalty|equivalent_driver_post_rewire_sandbox_enabled" tools/phase6/outputs/20260518T162404732015Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json tools/phase6/outputs/20260518T162911659007Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json
```

Result: no matches.

New structural/sandbox budget evidence was present in both plans:

```powershell
rg -n "clustered_sandbox_enabled|clustered_sandbox_global_candidate_cap|clustered_sandbox_close_relief_ratio|clustered_sandbox_safer_destination_relief_ratio|structural_rank_policy|final_consideration_global_cap" tools/phase6/outputs/20260518T162404732015Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json tools/phase6/outputs/20260518T162911659007Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json
```

Result: matches include `clustered_sandbox_enabled=false`, `clustered_sandbox_global_candidate_cap=8`, ratio values `0.9`/`0.75`, `structural_rank_policy=structural_rank_v1`, and `final_consideration_global_cap=8`.

## Valid Rejection Versus Infrastructure Failure

- `vtr_mcml_2025.1`: valid candidate no-promotion after apply/signoff evidence, rejected for unfavorable route-repair timing criticality shift.
- `logicnets_jscl_2025.1`: valid promotion with equivalence `PASS`.
- No benchmark failed due to missing config keys, schema mismatch, Java compile failure, worker-client validation failure, or obsolete ED sandbox override behavior.

## Remaining Risks

- `ReplicationCandidateEnvelope.java` still contains inactive helper methods and string constants from older TimingModel allocation/rank diagnostics. The final selector does not call those legacy selection paths, and public action params/benchmarks no longer expose the old keys. Full deletion of those inert helper methods belongs with the larger TimingModel cleanup prompt rather than this config-contract prompt.
- Generic sandbox execution is still a future implementation; this prompt only installs the public budget contract and evidence fields with the sandbox disabled by default.

## Commit

Commit required after review.

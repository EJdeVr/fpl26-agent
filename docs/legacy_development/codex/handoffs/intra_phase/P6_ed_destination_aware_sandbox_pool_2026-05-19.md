# P6 ED Destination-Aware Planning And Sandbox Pool Diversity - 2026-05-19

## Scope

Implemented two related clustered-replication planner improvements:

- Equivalent-driver planning now builds sink partitions per destination net before global structural ranking, instead of pairing a source-global partition list with every equivalent destination.
- The optional generic sandbox final chooser now receives a family-diverse consideration pool with an 11-edit global cap, while sandbox-disabled behavior remains the structural leader path.

No extra Vivado query, historical wiring memory, or benchmark-specific data source was added. The change uses existing repo-owned planner evidence: recovered sink sets, sink site evidence, equivalent-driver alternatives, structural rank evidence, and the existing sandbox edit-plan lowering.

## Code Changes

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SinkPartitioning.java`
  - Added destination-aware sink partition generation.
  - Destination-nearest partitions are generated before generic source-oriented partitions so the destination context cannot be crowded out by the old partition order.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - ED candidate collection now fetches a wider destination set and keeps up to two ranked partitions per destination.
  - Added ED destination-family evidence and propagated family keys through the envelope bridge.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/FinalConsiderationSetBuilder.java`
  - Raised default final consideration cap to 11.
  - Replaced the previous balanced tactic quota policy with `leader_then_family_diverse_structural_fill_v1`.
  - Always includes global/tactic leaders, then fills by family-diverse priority candidates, then by structural rank.
  - Logs `sandbox_family_key` in compact final-consideration summaries.
- `FfDriverFanoutReplication.java`, `LutCellReplicationPlanner.java`, `ShortConeReplicationPlanner.java`
  - Added production-path sandbox family keys to envelope score components, not only tactic-local scaffolding.
- `ReplicationCandidateEnvelope.java`
  - Carries sandbox family evidence into the `ClusteredCandidate` bridge used by final selection.
- `configs/action_presets.yaml`, `src/fpl26_agent/recipes/clustered_replication.py`, tests/fixtures
  - Raised `clustered_sandbox_global_candidate_cap` from 8 to 11.
  - Existing Python worker-count hard cap remains 8; medium preset still requests 6 workers.

## Validation

Unit/source tests:

```text
python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py -q
153 passed, 66 subtests passed

python -m pytest tests/unit/test_config.py tests/unit/test_rw_worker_client.py -q
56 passed, 20 subtests passed

python -m pytest tests/integration/test_rw_worker_clustered_replication_contract.py -q
11 passed, 1 skipped, 13 subtests passed

python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py tests/unit/test_config.py tests/unit/test_rw_worker_client.py -q
209 passed, 86 subtests passed

python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py -q
150 passed, 66 subtests passed
```

Java compile:

```text
javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main <all java/rw_worker sources>
passed
```

The first in-sandbox compile attempt hit `AccessDeniedException` reading the installed RapidWright jar under the Python installation. The same compile passed when run with approved access to that jar.

## Benchmark Evidence

Regressed rosetta ED, before the final family-bridge cleanup:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --benchmarks-root tools/phase6/tmp/regressed_rosetta_3d_k96 --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d_rendering_regressed_2025_1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6 --include-output-dcps
```

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260519T180715530003Z.json`
- Summary: `tools/phase6/outputs/20260519T180715530003Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/summary.md`
- Result: succeeded, promoted `+0.065427 MHz`
- Sandbox: 6 ED edit candidates, 12 paired measurements, 6 workers, `vivado_path_ensemble_rw_exact_delta`

Logicnets sandbox-enabled, before the family-bridge cleanup:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260519T181609366698Z.json`
- Summary: `tools/phase6/outputs/20260519T181609366698Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Result: succeeded, promoted `+0.979493 MHz`
- Issue found: final consideration set had 11 entries but only 3 executable sandbox edit plans because family keys were not propagated through the production envelope bridge.

Logicnets sandbox-enabled, after the family-bridge cleanup:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260519T182418627301Z.json`
- Summary: `tools/phase6/outputs/20260519T182418627301Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T182418627301Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: succeeded, promoted `+0.979493 MHz`
- Final consideration set: 11 candidates, cap 11, 3 active tactics
- Sandbox: 8 executable edit candidates, 16 paired measurements, 6 workers, `bounded_thread_pool`
- Sandbox outcome: inconclusive tie, structural leader proceeded and promoted

Regressed rosetta ED, after the envelope family-key cleanup and before the final ED plain-field bridge mapping:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --benchmarks-root tools/phase6/tmp/regressed_rosetta_3d_k96 --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d_rendering_regressed_2025_1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6 --include-output-dcps
```

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260519T183030942845Z.json`
- Summary: `tools/phase6/outputs/20260519T183030942845Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T183030942845Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: succeeded, promoted `+0.065427 MHz`
- Final consideration set: 6 ED candidates, cap 11, no pruning
- Sandbox: 6 edit candidates, 12 paired measurements, 6 workers, `bounded_thread_pool`
- Sandbox outcome: edit winner, `sandbox_delta_ps=-619.4999389648438`

After inspecting that plan, one evidence bridge issue remained: ED compact family summaries still displayed `ed|source|` because `selected_net` and `sandbox_family_key` were only copied under ED-prefixed diagnostic names. The final code maps those plain fields too. That final mapping was source-tested and compiled after the benchmark; the rosetta benchmark was not repeated again to avoid another near-identical Vivado run.

One non-useful logicnets benchmark was also run without explicit sandbox override:

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260519T181023856238Z.json`
- It succeeded and promoted `+0.979493 MHz`, but the benchmark harness reported sandbox disabled, so it was not used as sandbox-pool evidence.

## Findings

- The ED planner now produces destination-aware candidates and caps per destination family before the global structural/sandbox stages.
- The sandbox pool cap is 11, but executable sandbox edit count may be lower when the planner emits fewer safe candidates or exact duplicate edit-operation keys are deduplicated before sandbox execution.
- Logicnets now shows the intended 11-candidate final consideration pool and two worker waves when including paired no-op/edit measurements (`sandbox_parallel_candidate_count=16` with 6 workers).
- Rosetta regressed ED still emits only 6 safe ED edits in this input, so it does not fill the 11 cap; that is not a cap failure.

## Remaining Risks

- ED quality still depends on the structural two-net signals and fixed Vivado-path ensemble sandbox. Vivado remains final promotion truth; the sandbox is not a global timing oracle.
- The final ED regressed run promoted less than the previous k96 handoff run (`+0.065427 MHz` versus prior `+0.327470 MHz`) because the destination-aware planner selected a different valid ED edit. It is still a valid promotion, but ED structural ranking may need another focused quality pass if the goal is reliably recovering the best historical destination.
- No commit was made in this handoff pass.

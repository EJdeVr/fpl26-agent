# Path-1 Generation Policy LogicNets Checkpoint - 2026-05-21

## Scope

Implemented a planner-level generation policy so clustered replication can keep the broad diverse Vivado timing context while defaulting candidate generation to roots that touch Vivado path index 1 / the true worst path.

This is intentionally before sandbox. Sandbox still evaluates the final candidate pool and uses the broad timing context as probes, but non-primary timing roots no longer generate FF/LUT/short-cone/ED candidates by default.

## Code Changes

- Added action parameter `planning_root_generation_policy`.
- Supported policies:
  - `vivado_path_1_only_v1` - default preset behavior.
  - `diverse_near_critical_v1` - retains the broader ranked planning-root behavior for future experiments.
- Wired the parameter through:
  - `configs/action_presets.yaml`
  - Python normalization and RW worker validation
  - Java `ReplicationActionParams`
  - certificate schema and tests
- Updated `PlanningRootSelector` so default policy selects only roots touching path index 1 / true worst path and prunes other roots with `planning_root_generation_policy_non_primary`.

## Verification

Commands:

```powershell
python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
python -m py_compile src/fpl26_agent/recipes/clustered_replication.py src/fpl26_agent/sessions/rw_worker_client.py
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/planning_root_diagnostics/javac_path1_policy'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
python -m pytest tests/unit/test_replication_certificates.py tests/golden/test_replication_certificate_schema.py -q
python -m pytest tests/unit/test_phase6_benchmark_tool.py -q
```

Results:

- `212 passed, 104 subtests passed`
- Java compile passed
- `63 passed, 34 subtests passed`
- `5 passed`

## LogicNets Benchmark

The first in-sandbox Vivado attempt failed before any benchmark work with the known startup error:

```text
ERROR: [Common 17-356] Failed to install all user apps.
ERROR: [Common 17-39] 'load_features' failed due to earlier errors.
```

Reran the same command outside the session sandbox as requested.

Command:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 2
```

Artifact:

```text
tools/phase6/outputs/20260521T190412197911Z/logicnets_jscl_2025.1/replicate.clustered.medium/
```

Result:

- Status: succeeded
- Elapsed: 155.902s
- Candidates: 1
- Promoted: 1
- Fmax: 403.551251 MHz -> 404.530744 MHz
- Delta: +0.979493 MHz
- WNS: -0.978 ns -> -0.972 ns

Selected plan:

- `lut_cell_replication_v1`
- source cell: `layer0_inst/layer0_N25_inst/data_out[76]_i_19`
- source net: `layer0_inst/layer0_N25_inst/data_out[76]_i_19_n_0`
- driver pin: `layer0_inst/layer0_N25_inst/data_out[76]_i_19/O`
- target: `SLICE_X38Y276/A6LUT`
- moved sink: `layer0_inst/layer0_N25_inst/data_out[76]_i_18/I0`
- retained sink: `layer0_inst/layer0_N25_inst/data_out[76]_i_8/I1`

Planning root evidence:

- policy: `vivado_path_1_only_v1`
- raw critical paths: 49
- raw branch evidence: 201
- unique planning roots: 192
- selected roots: 6
- pruned roots: 186
- generation-policy skipped roots: 186

The previously flat FF candidate root `layer1_reg/data_out_reg[21]_rep__0` was pruned as non-primary:

```text
rank 10, prune_reason=planning_root_generation_policy_non_primary
```

Sandbox:

- status: ok
- decision: `affected_path_edit_winner`
- no-op score: 2330.000061 ps
- selected edit score: 2305.000061 ps
- delta: -25.0 ps
- sandbox candidates: 5

Replay summary:

```text
tools/phase6/tmp/sandbox_replay_summary_20260521T190818849054Z.json
```

## Caveats

- This makes the default single-edit Fmax policy stricter. The broad diverse path context remains collected and available, but only `diverse_near_critical_v1` will use non-primary roots for candidate generation.
- This does not remove the broader planning-root machinery.
- No sandbox comparator/timing semantics were changed by this checkpoint.

# P6 Six-Worker Generic Sandbox Benchmark Handoff

## Scope

Ran the requested generic clustered sandbox benchmark with six parallel workers on `vtr_mcml_2025.1`, a design known to produce a mixed sandbox consideration set. The first run exposed that the Python hard cap still reduced `--clustered-sandbox-worker-count 6` to `4`; this was a real configuration bug, not a benchmark issue.

The unrelated root `.gitignore` edit remains pre-existing and was not part of this change.

## Fix

- Raised the P6 clustered sandbox hard cap from `4` to `6` for both `replicate.clustered.small` and `replicate.clustered.medium` in `src/fpl26_agent/recipes/clustered_replication.py`.
- Updated `tests/unit/test_clustered_replication.py` so cap tests expect `6` and so an explicit six-worker request is not marked capped.
- Updated `docs/codex/test_inventory.md` with the six-worker benchmark evidence.

No Java code changes were required; Java already accepts the normalized worker count and `SandboxRunner` uses the supplied bounded executor size.

## Verification

Focused tests:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_phase6_benchmark_tool.py -q
```

Result:

```text
30 passed, 11 subtests passed
```

Initial benchmark that exposed the cap:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

Artifact root:

- `tools/phase6/outputs/20260519T000329859077Z/vtr_mcml_2025.1/replicate.clustered.medium/`

Result: promoted `+0.155375 MHz`, but plan evidence showed `sandbox_worker_count=4`, proving the request was capped before Java.

Fixed benchmark rerun:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

Artifact root:

- `tools/phase6/outputs/20260519T001101824789Z/vtr_mcml_2025.1/replicate.clustered.medium/`
- Plan: `tools/phase6/outputs/20260519T001101824789Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Summary: `tools/phase6/outputs/20260519T001101824789Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`

Result:

- Status: `succeeded`
- Candidate outcome: `PROMOTED`
- Fmax delta: `+0.155375 MHz`
- Selected tactic: `ff_driver_fanout_replication_v1`
- Route/hold/pulse: clean fast gate
- Equivalence: `PASS`
- Vivado opens: `2`
- RW reloads: `2`

## Sandbox Evidence

Fixed run plan evidence:

- `sandbox_enabled=true`
- `sandbox_status=ok`
- `sandbox_worker_count=6`
- `sandbox_execution_mode=bounded_thread_pool`
- `sandbox_parallel_candidate_count=6`
- `sandbox_candidate_count=5`
- `sandbox_noop_won=false`
- `sandbox_rw_critical_path_delay_ps=906.699951171875`

Per-candidate RapidWright critical-path delay:

| Order | Candidate | Delay ps | Unrouted Pins | Failure |
|---:|---|---:|---:|---|
| 0 | original no-op | `1291.4000244140625` | 0 | `none` |
| 1 | LUT | `2023.0` | 0 | `none` |
| 2 | LUT | `1749.199951171875` | 0 | `none` |
| 3 | LUT | `1749.199951171875` | 0 | `none` |
| 4 | LUT | `1764.5` | 0 | `none` |
| 5 | FF | `906.699951171875` | 0 | `none` |

These results make sense: the structural-only leader set contained LUT candidates, but the sandbox measured those edited/routed copies as worse than no-op, while the FF candidate was substantially better and then Vivado promoted it with the known `+0.155375 MHz` improvement.

## Risks

- This benchmark produced five edit candidates plus no-op, so it exercised six parallel sandbox jobs. It did not exercise a full eight-edit global cap case.
- Runtime remained similar to the earlier two-worker VTR sandbox run because most wall time is still Vivado/open/checkpoint and non-sandbox planner work, not just sandbox candidate measurement.

## Commit

Commit this fix, tests, memory update, and handoff. Do not stage the unrelated `.gitignore` edit.

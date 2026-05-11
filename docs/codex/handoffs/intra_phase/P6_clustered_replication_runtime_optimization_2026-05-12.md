# P6 Clustered Replication Runtime Optimization - 2026-05-12

## Scope
- Added a checkpoint before changing runtime behavior: `79c3902 Checkpoint before clustered replication runtime optimization`.
- Optimized only the RapidWright clustered-replication planning path for `ff_driver_fanout_replication_v1`.
- Kept certificate/equivalence, source classification, sink ownership, boundary proof, route, hold, pulse, promotion, and lifecycle gates unchanged.

## Implementation Notes
- The FF-only planner now rejects source primitives that cannot be used by any enabled replication tactic before exact sink recovery. This avoided spending grouped-sink proof work on LUT/CARRY/MUX sources when only `ff_driver_fanout_replication_v1` is enabled.
- FF legal placement targets are indexed once per supported source FF by clock region and reused across sink partitions. The planner no longer scans all device sites for every partition/target ranking call.
- Placement alternatives per sink partition are bounded by the existing `max_candidate_objects` budget instead of multiplying every sink partition by the full nearby-site candidate list.
- The pruning remains config-governed: it uses the existing action parameters rather than benchmark-name branches or new hidden thresholds.

## Validation
- Unit tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_promotion_gate.py`
  - Result: 106 passed.
- Java worker compile:
  - `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; out=Path('tools/phase6/_work/rw_worker_compile_check'); out.mkdir(parents=True, exist_ok=True); compile_worker(out); print(out)"`
  - Result: compile succeeded.

## Benchmark Evidence
| Run | DCP | Outcome | Total(s) | RW plan(s) | Notes |
|---|---|---:|---:|---:|---|
| `20260511T223618531702Z` | `vtr_mcml_2025.1` | promoted | 447.378 | 211.962 | Baseline before runtime patch. |
| `20260511T224657784611Z` | `vtr_mcml_2025.1` | promoted | 337.102 | 102.838 | After unsupported-source early rejection and FF placement index. Same `+0.155375 MHz` Fmax delta. |
| `20260511T225550151169Z` | `vtr_mcml_2025.1` | promoted | 284.362 | 49.645 | After placement-alternative budget. Same `+0.155375 MHz` Fmax delta and equivalence PASS. |
| `20260511T230121419618Z` | `rosetta_3d-rendering_2025.1` | rejected | 151.614 | 15.218 | Clean candidate rejected with `selected_sinks_not_timing_relevant_after_repair`, `0.0 MHz` delta. |
| `20260511T230419003018Z` | `ispd16_example2_2025.1` | partial timeout | n/a | 87.719 | Planned/applied known `inst_672 -> net_519` controlled clone at `SLICE_X158Y298/AFF`, then external command timed out after candidate checkpoint open; orphaned tool processes were stopped and generated DCPs cleaned. |

## Runtime Interpretation
- The largest fixed bottlenecks after the planner changes are outside this seam: Vivado checkpoint open/reopen, route repair, checkpoint save, and contest timing extraction.
- Within the clustered-replication algorithm, the remaining expensive work is real candidate application/repair or large accepted topology evaluation, not unsupported source proof churn.
- The vtr evidence is the cleanest runtime comparison because it preserved the exact promoted Fmax delta while cutting RW planning from about 212s to about 50s.

## Cleanup
- Generated DCP/EDF binaries from the benchmark iterations above were deleted after JSON/Markdown/log evidence was preserved.
- No Vivado, Python, or RapidWright worker processes were left running.

## Remaining Work
- The ispd16 sanity run should be rerun when the machine is quiet; the partial artifact selected the expected topology but did not reach final timing/signoff before the external timeout.
- If further clustered-replication runtime work is needed, the next likely target is not more pre-apply proof pruning. It is reducing expensive accepted-topology application loops and avoiding Vivado reopen/repair/save cycles for candidates whose score says they are unlikely to beat the current best.
- For rosetta_3d, runtime is now acceptable, but quality still needs better timing-relevant large-fanout partition selection.

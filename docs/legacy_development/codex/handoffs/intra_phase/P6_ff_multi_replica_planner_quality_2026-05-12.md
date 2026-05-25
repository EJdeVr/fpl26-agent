# P6 FF Multi-Replica Planner Quality - 2026-05-12

## Scope
- Added a safe pre-change checkpoint: `611b422 Checkpoint before FF multi-replica planner quality`.
- Tightened `ff_driver_fanout_replication_v1` planner quality for large-fanout/multi-replica controlled FF clones.
- Kept proof philosophy unchanged: no certificate weakening, no ambiguous sink acceptance, and Vivado remains route/hold/pulse/timing authority.

## Implementation Notes
- FF candidate scoring now records whether the timing-critical sink is actually moved to a replica, which replica owns it, moved-sink fraction, marginal route reduction per replica, replica-count overhead, average boundary cost, raw total boundary cost, and Q-vs-boundary dominance.
- Multi-replica boundary cost is treated as topology cost instead of only per-pin evidence. This makes extra replicas pay for added D/C/CE/SR/control loads.
- Large-fanout controlled FF candidates are rejected before apply when:
  - the critical sink is not moved and no load-only proof exists: `critical_sink_not_moved_for_large_fanout`
  - the critical sink is moved but the replica is not physically better: `critical_sink_replica_not_closer`
  - extra replicas do not buy enough marginal Q benefit: `clone_count_overhead_too_high`
  - boundary cost dominates Q-side savings: `large_fanout_boundary_cost_dominates_q_savings`
- Clean no-gain promotion-gate diagnosis now recognizes the same large-fanout evidence if a candidate reaches post-apply signoff.

## Validation
- Unit tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_promotion_gate.py`
  - Result: 106 passed.
- Java worker compile:
  - `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; out=Path('tools/phase6/_work/rw_worker_compile_check'); out.mkdir(parents=True, exist_ok=True); compile_worker(out); print(out)"`
  - Result: compile succeeded.

## Benchmark Evidence
| Run | DCP | Outcome | Key Evidence |
|---|---|---|---|
| `20260512T080532470765Z` | `rosetta_3d-rendering_2025.1` | rejected after clean candidate | Intermediate run moved the critical sink with one replica, but moved only 9/174 sinks; `predicted_route_span_reduction=0.003498`, `average_boundary_route_cost_per_replica=1.0`, Fmax `270.929287 -> 260.688217 MHz`. |
| `20260512T081003659603Z` | `rosetta_3d-rendering_2025.1` | rejected before apply | Final behavior: 660 controlled topologies evaluated, all rejected before mutation. Rejection: `large_fanout_boundary_cost_dominates_q_savings`; no RW apply, no Vivado repair/save, one Vivado open. |
| `20260512T084404946744Z` | `vtr_mcml_2025.1` | promoted | Known positive split preserved. Fmax `62.247121 -> 62.402496 MHz`, delta `+0.155375 MHz`; source `one__7_q_reg[16]`, critical sink moved, equivalence PASS. |
| `20260512T081155284908Z` | `ispd16_example2_2025.1` | external-tool timeout | Planner still selected the expected strong topology: `inst_672 -> net_519`, one replica at the expected controlled FF split, critical sink moved, `predicted_route_span_reduction=0.594297`, score `0.593998`. The run timed out on a later Vivado `open_checkpoint` marker while reopening `working_best_0.dcp`; no final promotion verdict from this run. |

## Cleanup
- Generated DCP/EDF files from the runs above were deleted after JSON/Markdown/log evidence was preserved.
- The large preserved ispd16 rollback DCP was deleted; its failure evidence remains in timeline JSON/Markdown.
- No Vivado, Python, or RapidWright worker processes were left running.

## Remaining Work
- ispd16 still needs a clean full benchmark rerun under a stable Vivado session. The planner evidence looks correct, but the latest run did not reach signoff due a Vivado marker timeout while reopening the working-best DCP.
- rosetta_3d now has a stronger final FF-driver answer for the current lone/source-FF tactic: every bounded controlled topology either failed to move the critical sink or had Q-side benefit too small for the boundary cost. A future improvement would require a different tactic, such as compound source+FF cloning or a more global clustered replication tactic, not just applying the current FF clone.

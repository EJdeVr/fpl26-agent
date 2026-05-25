# P6 Controlled FF Multi-Replica Checkpoint - 2026-05-12

## Scope
- Hardened `ff_driver_fanout_replication_v1` so the controlled FF-clone path is no longer limited to one replica.
- Medium `max_replicas` is no longer treated as an independent "4 clone" preset heuristic. The effective replica capacity is derived from `max_sink_groups - 1`, `max_changed_cells`, and `max_changed_nets - 1`; the worker then chooses the actual replica count from proven sink topology.
- Kept certificate/equivalence philosophy strict: RapidWright still decides exact sink ownership, applies exact sink groups to exact replica Q nets, and Vivado only repairs the already-decided topology.

## Implementation Notes
- Java worker:
  - `SinkPartitionPlan` now carries multiple replica sink groups.
  - FF planning enumerates clock-region/site-cluster partitions up to the normalized replica capacity instead of fixed candidate sizes.
  - Placement search returns one legal site/BEL per replica group and avoids duplicate site/BEL choices within a topology.
  - Controlled FF preconditions, apply, and post-apply proof loop over all selected replicas.
  - Search/reporting distinguishes `controlled_lone_ff_clone_allowed` and `controlled_multi_ff_clone_allowed`.
- Python/config:
  - Medium preset now requests `max_sink_groups: 19`, `max_replicas: 18`, aligned with `max_changed_cells: 18`.
  - Medium hard caps now allow larger grouped FF search, while normalization still caps by changed-object topology capacity.
  - No-gain FF-driver diagnosis can now report `selected_sinks_not_timing_relevant_after_repair` when a clean large-fanout split moves clusters that do not improve the critical sink distance.

## Validation
- Unit tests:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py tests/unit/test_promotion_gate.py`
  - Result: 106 passed.
- Java worker compile:
  - `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; out=Path('tools/phase6/_work/rw_worker_compile_check'); out.mkdir(parents=True, exist_ok=True); compile_worker(out); print(out)"`
  - Result: compile succeeded.
- Benchmark:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter rosetta_3d-rendering --max-dcps 1`
  - Latest run: `20260511T222746774221Z`
  - Outcome: rejected, no promotion.
  - Physical evidence: selected a two-replica controlled FF clone on `fragments_x_load_reg_6451_reg[1]_rep__1`, with exact planned/actual placement at `SLICE_X84Y239/AFF` and `SLICE_X91Y252/AFF`. Post-apply topology proof passed with two FDRE clones, route repair was clean, hold/pulse fast gate was clean.
  - Timing: `270.929287 -> 270.929287 MHz` (`0.0 MHz` delta).
  - Rejection reason: `selected_sinks_not_timing_relevant_after_repair`, because the chosen large-fanout split moved two non-critical sink clusters while `critical_sink_driver_distance_reduction` was `0.0`.

## Remaining Work
- The path now supports multi-replica controlled FF cloning, but rosetta_3d shows the planner still needs better timing relevance in large-fanout partition selection. It should prefer partitions that actually move the critical sink cluster or otherwise prove that reducing load on the original critical driver can help.
- Search runtime rose with larger replica/group capacity: rosetta_3d planning evaluated 4180 controlled topologies and RW planning took about 44.4 seconds. Runtime pruning should be evidence-based, for example by dropping partitions whose moved groups have no timing relevance before site/BEL enumeration.
- Multi-replica support should be rerun on the rest of the five-DCP FF-driver set before calling this tactic production-ready.

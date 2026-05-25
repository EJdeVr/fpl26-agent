# P6 LUT Candidate Budget - 2026-05-13

## Context
- Goal: keep `lut_cell_replication_v1` candidate topology generation bounded by `max_candidate_objects` after the LUT placement index made placement lookup cheaper.
- Prior issue: LUT placement alternatives were requested from `lutReplicaLimit`, so candidate count could still scale with sources, partitions, alternatives, and replica groups.
- Philosophy preserved: geometry only bounds candidate generation, TimingModel remains a bounded ranking/pruning aid on surviving candidates, and Vivado remains final truth.

## Implementation
- Added a LUT-only per-partition alternative budget helper in `ClusteredReplicationService`.
- The helper computes `ceil(max_candidate_objects / max(1, lutPartitions.size()))`, capped by the LUT replica/placement alternative limit.
- The planner now spends one remaining LUT candidate-topology budget across the planning pass. Once exhausted, later LUT partitions are skipped with budget evidence instead of legality/proof rejection.
- LUT placement alternatives are generated with the effective per-partition budget rather than `lutReplicaLimit`.
- The LUT alternative helper explicitly caps returned multi-replica combinations at `maxAlternatives`; the FF helper was left unchanged.
- Added diagnostics fields:
  - `lut_partition_count`
  - `lut_max_candidate_objects`
  - `lut_max_placement_alternatives_per_partition`
  - `lut_candidate_topology_budget`
  - `lut_candidate_topologies_evaluated`
  - `lut_candidate_topologies_budget_capped`
  - `lut_candidate_budget_evidence`

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m pytest tests/unit/test_worker_feature_source.py -q` -> passed, 80 tests and 6 subtests.
- `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/lut_budget_compile/rw_worker_classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"` -> passed.
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q` -> passed, 136 tests and 33 subtests.
- Requested benchmark smoke first failed in the sandbox before Vivado startup with the known `load_features` user-app issue.
- Reran the requested smoke outside the sandbox with approval:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm lut_cell_replication_v1 --filter rosetta_3d-rendering --max-dcps 1 --compile-worker always`
  - Run id: `20260513T182259171710Z`
  - Scenario/design: `rosetta_3d-rendering_2025.1` / `replicate.clustered.medium`
  - Outcome: benchmark command succeeded; candidate rejected, no promotion.
  - Stop reason: `iteration_bound`
  - Rejection reason: `unrecoverable_source_net_sinks`
  - Contest before/after: Fmax `270.929287 MHz`, WNS `-2.153 ns`
  - Delta: Fmax `0.0 MHz`, WNS `0.0 ns`
  - Apply was not called; equivalence was not run.

## Artifact Evidence
- Timeline: `tools/phase6/outputs/20260513T182259171710Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan artifact: `tools/phase6/outputs/20260513T182259171710Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Extracted LUT budget counters:
  - `lut_sources_searched: 5`
  - `lut_partition_count: 160`
  - `partitions_searched: 8`
  - `lut_max_candidate_objects: 24`
  - `lut_max_placement_alternatives_per_partition: 3`
  - `lut_candidate_topology_budget: 24`
  - `lut_candidate_topologies_evaluated: 24`
  - `candidate_topologies_evaluated: 24`
  - `lut_candidate_topologies_budget_capped: 160`
  - `lut_placement_search_mode: indexed_by_region`
  - `lut_placement_alternative_search_calls: 8`
  - `lut_placement_alternative_result_count: 24`
  - `lut_placement_alternative_search_ms: 23.529`
- Interpretation: generated LUT partition pressure was bounded by the configured `max_candidate_objects=24`; budget caps appeared as planner evidence and did not add safety/proof rejection reasons.

## Remaining Risks
- The benchmark rejected before mutation because no safe supported LUT plan survived source/sink/boundary checks; this is evidence-backed rejection, not promotion.
- The cap is intentionally deterministic and may skip later partitions when the budget is exhausted. The artifact now records that as budget evidence so future tuning can distinguish budget pressure from legality failure.

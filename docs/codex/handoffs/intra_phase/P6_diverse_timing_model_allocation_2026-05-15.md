# P6 Diverse TimingModel Allocation Handoff

## Context
- Started from clean git status at `cc219d3` (`Enforce equivalent-driver sandbox confidence`).
- The prior global TimingModel allocator spent `timing_estimate_max_candidates` by walking the pre-timing rank order, so repeated same-source/same-tactic candidates could consume the whole budget before other tactics were measured.
- This seam keeps TimingModel planner-only and does not change Vivado attempt policy.

## Code Changes
- `ReplicationCandidateEnvelope`
  - Replaced rank-prefix allocation with `diversity_global_tactic_source_fill_v1`.
  - Allocation stages:
    1. top global ranked candidates,
    2. per-tactic quota with source/scope deduplication,
    3. final fill by rank if budget remains.
  - Candidate evidence now includes `cross_tactic_pre_timing_rank`, allocation policy/stage, request index, source/scope key, requested-per-tactic map, duplicate source/scope skip count, max budget, per-tactic quota, and selected timing ranks.
  - Cross-tactic summary counters now include `timing_allocation_policy`, `timing_allocation_requested_per_tactic`, `timing_allocation_skipped_duplicate_source_scope_count`, `timing_allocation_selected_candidate_ranks`, and detailed selected rows.
  - Equivalent-driver post-rewire sandbox behavior remains fixed-top-candidate: sandbox timing is still deferred until an equivalent-driver rank leader is checked, then forced through the existing leader path and one-sandbox budget.
- `configs/action_presets.yaml`
  - Medium clustered replication TimingModel budget changed from `8` to `12`.
  - Small remains `4`.
- `src/fpl26_agent/recipes/clustered_replication.py`
  - Small/medium hard caps now match the preset budgets (`4` and `12`) so normalized params cannot silently expand the TimingModel allocation budget.
- Tests updated in `test_worker_feature_source.py`, `test_action_presets.py`, and `test_clustered_replication.py`.
- Repo memory updated: `repo_map.md`, `dependency_map.md`, `interface_inventory.md`, and `test_inventory.md`.

## Verification
- Unit slice:
  - `python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py tests/unit/test_rw_worker_client.py -q`
  - Result: `156 passed, 33 subtests passed`.
- Direct Java compile:
  - Discovered RapidWright jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled `java/rw_worker/src/main/java/**/*.java` to `java/rw_worker/build/classes/java/main` with direct `javac`.
  - Result: passed.

## Notes
- No benchmark smoke was requested for this seam.
- No new config keys were added; the allocator is deterministic inside the worker and uses the existing `timing_estimate_max_candidates` budget.
- Vivado attempts remain bounded by `first_non_suppressed_ranked_candidate_only`.
- RapidWright TimingModel output remains comparative planner evidence only and is not certificate, equivalence, hold, pulse, or promotion truth.

# P6 Budget Evidence And Diversity Reserve - 2026-05-15

## Scope

Implemented Prompt 15: structured budget/ranking evidence plus a bounded TimingModel diversity reserve for clustered replication.

The change is allocator/evidence-only. It does not weaken source, boundary, placement, path-impact, changed-object, ownership, certificate, route, hold, pulse-width, equivalence, or promotion gates. It does not increase `timing_estimate_max_candidates` or Vivado attempts. Equivalent-driver still uses the one-leader sandbox policy.

## Code Changes

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
  - Added timing budget policy evidence:
    - `budget_policy`
    - `timing_budget_policy`
    - `timing_budget_total`
    - `timing_budget_reserved_for_diversity`
    - `timing_budget_used_by_tactic`
    - `timing_budget_skipped_by_tactic`
    - `skipped_by_cap_counts`
    - `skipped_by_cap_examples`
    - `selected_timing_candidate_ranks`
    - `selected_timing_candidate_tactics`
    - `selected_timing_candidate_source_scopes`
    - `duplicate_source_scope_skip_count`
    - `rank_prune_reason_counts`
    - `timing_candidate_selection_trace`
  - Added a deterministic reserve inside the existing TimingModel budget:
    - reserve only activates when `timing_estimate_max_candidates >= 8`
    - reserve only activates when structurally safe TimingModel-eligible candidates exceed the budget
    - reserve size is bounded to 1 or 2 slots
    - reserve candidates must already be non-hard-rejected and `MODEL_ELIGIBLE` or `VIVADO_ELIGIBLE`
    - unused reserve falls back to rank fill, preserving single-tactic coverage
  - Kept cross-tactic rank floor diagnostic-only.
  - Kept planned Vivado attempts at one ranked candidate.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Added budget/cap summaries to FF/LUT/short-cone search summaries and runtime counters.
  - Added cap/example evidence for known bounded planner caps without changing cap behavior.

- `tests/unit/test_worker_feature_source.py`
  - Added source-contract checks for the budget policy fields, reserve stages, cap evidence, and unchanged hard-cap policy.

## Verification

Unit/source tests:

```text
python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py tests/unit/test_rw_worker_client.py tests/unit/test_replication_certificates.py -q
217 passed, 63 subtests passed
```

Direct Java compile:

```text
javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main java/rw_worker/src/main/java/**/*.java
passed
```

The first sandboxed compile attempt hit a Windows access-denied exception reading the RapidWright jar under Python site-packages. Re-running direct `javac` outside the sandbox passed.

## Focused Smokes

### logicnets_jscl_2025.1 mixed

- Run: `20260515T150137353956Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T150137353956Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260515T150137353956Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan: `tools/phase6/outputs/20260515T150137353956Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted short-cone, `+0.979493 MHz`, equivalence PASS, route/hold/pulse clean.
- Vivado opens/RW reloads: 2/2.
- Budget evidence:
  - `timing_budget_total: 12`
  - `timing_budget_reserved_for_diversity: 1`
  - `timing_budget_used_by_tactic: {lut_cell_replication_v1: 2, short_cone_replication_v1: 10}`
  - `timing_budget_skipped_by_tactic: {lut_cell_replication_v1: 30, short_cone_replication_v1: 54}`
  - `skipped_by_cap_counts` includes duplicate source/scope and TimingModel budget exhaustion.
  - `planned_vivado_attempts_from_ranker: 1`

### rosetta_3d-rendering_2025.1 forced equivalent-driver

- Run: `20260515T150712203776Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T150712203776Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260515T150712203776Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan rejection: `tools/phase6/outputs/20260515T150712203776Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: structured planner rejection, `equivalent_driver_post_rewire_sandbox_regression`.
- Vivado opens/RW reloads: 1/1, no apply.
- Equivalent-driver policy evidence:
  - only leader sandbox evidence is complete
  - `equivalent_driver_sandbox_candidate_checked: true`
  - `equivalent_driver_sandbox_regression_detected: true`
  - `equivalent_driver_sandbox_effective_benefit_ps: -55.0`
  - `equivalent_driver_sandbox_worst_moved_sink_benefit_ps: -55.0`
  - all equivalent-driver candidates pruned for the pass.

### vtr_mcml_2025.1 forced FF

- Run: `20260515T150847471070Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T150847471070Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260515T150847471070Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan: `tools/phase6/outputs/20260515T150847471070Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted FF-driver fanout, `+0.155375 MHz`, equivalence PASS, route/hold/pulse clean.
- Vivado opens/RW reloads: 2/2.
- Budget evidence:
  - `timing_budget_total: 12`
  - `timing_budget_reserved_for_diversity: 1`
  - `timing_budget_used_by_tactic: {ff_driver_fanout_replication_v1: 12}`
  - `timing_budget_skipped_by_tactic: {ff_driver_fanout_replication_v1: 10}`
  - `planned_vivado_attempts_from_ranker: 1`

## Notes

- The reserve may be enabled but unused when all distinct tactic/source opportunities are already covered by normal allocation; unused reserve slots return to rank fill.
- Budget evidence is intentionally descriptive. It does not rescue candidates that fail structural proof or hard caps.
- No benchmark-specific logic was added.


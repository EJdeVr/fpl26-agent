# Runtime Loop

The final runtime loop lives in `src/fpl26_agent/runtime/loop.py` as `run_optimizer_loop(context)`.

It is the primary control-flow owner for the CLI and current optimizer smoke path. It does not call the old controller loop.

## Inputs

`RunContext` carries the state the loop needs:

- `RunIdentity`: run id plus optional benchmark/scenario ids
- `RunPaths`: input checkpoint, official output, scratch root, artifacts, logs, worker home
- config and policy thresholds
- `CheckpointManager`
- persistent Vivado and RapidWright session objects
- optional `ActionRegistry`
- optional `ActionPlanner`
- optional feature cache and measurement-provider factory test seam
- run-level diagnostics policy
- `RunBudget`

If no planner is supplied, the loop uses `NullPlanner`.

## Loop Shape

1. Initialize the official checkpoint through `CheckpointManager.initialize_official()`.
2. Enter persistent Vivado and RapidWright sessions.
3. Load the initial working best through `ToolStateTracker.load_initial_best(...)`.
4. Measure the loaded best through `MeasurementProvider`.
5. Stop with `wall_time_budget_exhausted` before planning if the run wall-clock budget is already spent.
6. Build a `PlanningRequest` from provider-backed compact planning context, the compatibility feature snapshot, current metrics, action specs, compact prompt-level previous attempts, remaining budget, and runtime stop-policy metadata.
7. Ask the planner for a `PlannerDecision`.
8. Stop cleanly if the planner returns `stop`.
9. Stop with `wall_time_budget_exhausted` if time expires after planning but before action execution.
10. Validate the selected `action_id` and params through `ActionRegistry`.
11. Fetch the executable action object with `registry.get_action(...)`.
12. Call `action.prepare(...)`.
13. Assert tool-state readiness using the action tool contract.
14. Call `action.execute(...)` with an `ActionExecutionRequest`.
15. If no mutation occurred, restore dirty tool state and record a rejected candidate.
16. If mutation occurred, record the saved candidate, write recipe provenance, and run the promotion gate.
17. On rejection, the promotion gate and tool-state lifecycle restore clean best.
18. On promotion or accepted-neutral outcome, the official output is updated and engines are synchronized.
19. Remeasure only after an accepted checkpoint. Rejected and no-design-change attempts append compact prompt-level previous-attempt history for the next planner request without invalidating current-design feature caches.
20. Stop after candidate handling with `wall_time_budget_exhausted` when time is spent, or `no_promotion_attempt_limit` when too many executed candidates have failed to promote contest-clock Fmax.
21. Return `RuntimeRunResult`.

## Measurement

`runtime.measurement_provider.MeasurementProvider` is the runtime-facing facade for current-best measurement. The runtime loop constructs it after `ToolStateTracker.load_initial_best(...)`, passing the active Vivado session, RapidWright worker, lifecycle-derived checkpoint identity, contest clock, feature extraction config, thresholds, benchmark identity, and a per-run feature stage cache.

`runtime.measurement.measure_current_best(...)` remains the public compatibility wrapper and the default-compatible injection seam for tests. The loop still honors a custom `measure_fn`; when no override is supplied it uses `MeasurementProvider` directly.

The provider calls the production evidence extractor in `fpl26_agent.features.extraction` first, then derives contest-clock metrics and the compatibility `critical_paths` tuple from the evidence-first Vivado critical-path export. It no longer runs the legacy contest critical-path query on the default measurement path. The fast gate still runs as a separate legality check. The external attribute is still named `feature_snapshot`, but `feature_snapshot.to_dict()` now returns the evidence-first bundle with `global_context` and `candidate_path_group_snapshot`.

The evidence extractor uses Vivado for timing export, failing-seed path evidence, generated path-group Tcl resolution, hold evidence, blocker checks, and congestion reporting. It uses RapidWright for bounded physical/routing enrichment on the same checkpoint identity. Cross-group context and derived evidence flags are computed from that extracted evidence. Runtime measurement no longer uses the old flat RapidWright `get_feature_snapshot` response as its feature source of truth.

Measurement is deliberately independent of planners, actions, recipes, benchmarks, and controller compatibility. The extractor builds clean current-design evidence. Compact prompt-level `previous_attempts` records are built from existing candidate/action/provenance data and kept as planner history rather than injected into the extracted global design context.

Previous-attempt records are not part of the feature stage cache key. After a rejected or no-design-change attempt returns to the same lifecycle-derived clean best, the runtime preserves a legacy feature-overlay record for provider/global-context compatibility when the promotion gate produced one, and separately appends a compact prompt-history record for the next `PlanningRequest.previous_attempts`. Promotions and accepted-neutral candidates advance lifecycle generation/checkpoint identity, so provider-backed measurement naturally misses the old cache entry and recomputes for the new design.

## Runtime Stop Policies

`config.runtime.run_wall_time_limit_sec` is passed into `RunBudget` for all planner modes unless a caller explicitly supplies a run-level `max_seconds` override. The timer starts when `RunContext.from_config(...)` creates the budget, before initial measurement. The loop checks this budget before each planner call, after an action has been chosen but before execution starts, and after each executed candidate attempt.

`config.runtime.no_promotion_attempt_limit` counts executed candidate attempts since the last promoted contest-clock Fmax improvement. Rejected candidates, no-design-change/action-failure candidates, and accepted-neutral candidates increment the counter. A candidate with `promoted=True` and outcome `PROMOTED` resets it. Planner `stop`/`invalid` decisions and LLM feature-only rounds do not count because no candidate attempt has executed.

Before each planner call, the runtime merges a compact warning block into `PlanningRequest.planning_context`:

```json
{
  "runtime_stop_policy": {
    "attempts_since_last_promotion": 4,
    "no_promotion_attempt_limit": 5,
    "is_last_no_promotion_attempt": true
  }
}
```

This metadata is informational for planners. The runtime remains the authority for stopping.

## Diagnostics Policy

`RunContext` carries a `RunDiagnosticsPolicy` from `fpl26_agent.diagnostics.policy`. The runtime loop, `MeasurementProvider`, `FeatureProvider`, and benchmark bridge use that run-level policy to distinguish compact correctness evidence from optional verbose diagnostics.

Production diagnostics keep checkpoint identity, metrics, validated action params, candidate records, recipe provenance, promotion results, equivalence records, official-output identity, compact planner/action records, and compact tool-state evidence. Debug and benchmark profiles may opt into full planner decisions, prepared/execution records, tool-state snapshots, feature operation timelines, raw generated Tcl text, and per-call benchmark artifacts.

## Feature Views

Feature extraction still assembles the full evidence snapshot and artifact bundle. Compact projection helpers now live under `fpl26_agent.features.views`:

- global feature view
- generated path-group index and current-most-critical group view
- one-group feature view
- overlap summary and represented pair-overlap views
- group-scoped route-pressure view
- runtime scope view for validated execution-scope data

`features.llm_matrix.build_llm_feature_matrix(...)` builds the compact `final_feature_matrix.json` projection from the evidence snapshot by composing the current feature views. The runtime loop does not treat the view modules as execution authorities and they do not run Vivado, RapidWright, or feature extraction.

The default planner request now includes a compact provider-backed `planning_context` with global features, group index, most-critical group features, and overlap summary when available. Compact previous-attempt history is carried on `PlanningRequest.previous_attempts`. `get_global_features()` itself stays clean and contains current-design implementation state, clocking, timing, and lazy RapidWright design-size/utilization data. It also carries a small `snapshot_summary` and keeps the legacy `feature_snapshot` dictionary for existing scripted planner compatibility. Default planning context does not expose raw generated Tcl; runtime-scope Tcl remains requestable only through the runtime-scope feature view.

## Candidate Authority

Actions may produce candidates, but they do not promote them. Promotion goes only through `validation.promotion_gate.run_promotion_gate(...)`; accepted-neutral checkpoint transitions also use that gate. The gate checks fast legality, contest-clock Fmax, equivalence, persistence, and checkpoint synchronization.

The durable contest-facing checkpoint is `official_output.dcp`. Candidates are scratch files until the promotion gate accepts them.

## Current Supported Execution

The current runtime loop supports:

- measure-only behavior through `max_iterations=0`
- clean no-action behavior through `NullPlanner`
- scripted physopt behavior through the executable `physopt.design` action. It runs plain `phys_opt_design` when `physopt_options` is empty, or any unique combination of supported physopt option names. It runs globally when no path groups are supplied, or against generated candidate groups supplied through `target_path_group_ids`.
- LLM benchmark planner behavior through `LlmPlanner` when the benchmark selects `llm-manual` or `llm-codex`. The runtime still receives only a normal `PlannerDecision`, validates registered action IDs, executes registered actions, and owns promotion/rollback.

Planner-visible specs are executable-only by default. Metadata-only preset specs can be requested explicitly for diagnostics, but normal planner requests should not expose actions that the runtime loop cannot execute.

## Result Shape

The loop returns `RuntimeRunResult`, which includes:

- run identity and status
- stop reason
- baseline/current/final metrics where available
- feature snapshot
- iteration records
- candidate records
- action attempt records
- promotion summary
- action catalog snapshot
- planner/action trace records
- tool-state snapshots
- artifact paths

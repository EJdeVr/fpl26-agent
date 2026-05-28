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
- `RunBudget`

If no planner is supplied, the loop uses `NullPlanner`.

## Loop Shape

1. Initialize the official checkpoint through `CheckpointManager.initialize_official()`.
2. Enter persistent Vivado and RapidWright sessions.
3. Load the initial working best through `ToolStateTracker.load_initial_best(...)`.
4. Measure the loaded best with `measure_current_best(...)`.
5. Build a `PlanningRequest` from the feature snapshot, current metrics, action specs, previous attempts, and remaining budget.
6. Ask the planner for a `PlannerDecision`.
7. Stop cleanly if the planner returns `stop`.
8. Validate the selected `action_id` and params through `ActionRegistry`.
9. Fetch the executable action object with `registry.get_action(...)`.
10. Call `action.prepare(...)`.
11. Assert tool-state readiness using the action tool contract.
12. Call `action.execute(...)` with an `ActionExecutionRequest`.
13. If no mutation occurred, restore dirty tool state and record a rejected candidate.
14. If mutation occurred, record the saved candidate, write recipe provenance, and run the promotion gate.
15. On rejection, the promotion gate and tool-state lifecycle restore clean best.
16. On promotion, the official output is updated and engines are synchronized.
17. Remeasure after promotion, and also after a physopt attempt that produced compact stable-ID attempt history.
18. Return `RuntimeRunResult`.

## Measurement

`runtime.measurement.measure_current_best(...)` calls the production evidence extractor in `fpl26_agent.features.extraction` first, then derives contest-clock metrics and the compatibility `critical_paths` tuple from the evidence-first Vivado critical-path export. It no longer runs the legacy contest critical-path query on the default measurement path. The fast gate still runs as a separate legality check. The external attribute is still named `feature_snapshot`, but `feature_snapshot.to_dict()` now returns the evidence-first bundle with `global_context` and `candidate_path_group_snapshot`.

The evidence extractor uses Vivado for timing export, failing-seed path evidence, generated path-group Tcl resolution, hold evidence, blocker checks, and congestion reporting. It uses RapidWright for bounded physical/routing enrichment on the same checkpoint identity. Cross-group context and derived evidence flags are computed from that extracted evidence. Runtime measurement no longer uses the old flat RapidWright `get_feature_snapshot` response as its feature source of truth.

Measurement is deliberately independent of planners, actions, recipes, benchmarks, and controller compatibility. The runtime may pass compact `previous_attempts` records into the extractor after physopt attempts; those records use stable `target_candidate_group_ids` and appear under `global_context.previous_attempts`.

There is no separate `MeasurementProvider` package in this checkout. The runtime loop still receives a `measure_fn` dependency whose default is `measure_current_best(...)`.

## Feature Views

Feature extraction still assembles the full evidence snapshot and artifact bundle. Compact projection helpers now live under `fpl26_agent.features.views`:

- global feature view
- generated path-group index and current-most-critical group view
- one-group feature view
- overlap summary and represented pair-overlap views

`features.llm_matrix` remains the compatibility module used by `final_feature_matrix_from_snapshot(...)`. The runtime loop does not treat the view modules as execution authorities and they do not run Vivado, RapidWright, or feature extraction.

## Candidate Authority

Actions may produce candidates, but they do not promote them. Promotion goes only through `validation.promotion_gate.run_promotion_gate(...)`, which checks fast legality, contest-clock gain, equivalence, persistence, and checkpoint synchronization.

The durable contest-facing checkpoint is `official_output.dcp`. Candidates are scratch files until the promotion gate accepts them.

## Current Supported Execution

The current runtime loop supports:

- measure-only behavior through `max_iterations=0`
- clean no-action behavior through `NullPlanner`
- scripted physopt actions through executable `PhysOptAction` objects. The runtime supports legacy `physopt.runtime`/`physopt.explore` plus the directive-specific `physopt.*_opt`/hold-fix actions. New directive actions run globally when no path groups are supplied, or with either generated `target_path_group_ids` or existing `vivado_path_groups`.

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

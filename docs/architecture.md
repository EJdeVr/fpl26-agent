# Architecture

`fpl26-agent` is a local ECO optimizer for routed UltraScale+ checkpoints. The architecture is intentionally bounded: Python decides what to try, Vivado proves legality and timing, and RapidWright supplies fast physical analysis plus local checkpoint edits.

## Runtime Split

- Python runtime: `src/fpl26_agent/runtime/`
  Owns run context, measurement, planner/action dispatch, tool-state tracking, candidate records, and promotion orchestration.
- Planner interfaces: `src/fpl26_agent/planning/`
  Provide pure decision interfaces. A planner can stop or choose a registered action, but it cannot emit arbitrary tool commands.
- Action registry: `src/fpl26_agent/actions/`
  Defines allowed action IDs, parameter schemas, tool contracts, equivalence modes, and executable action objects.
- Recipes: `src/fpl26_agent/recipes/`
  Contain deterministic tool-facing implementations. Current runtime-loop execution is wired for Vivado physopt actions. RapidWright custom recipes remain available as recipe internals and are not all wrapped by executable runtime actions yet.
- Vivado session: `src/fpl26_agent/sessions/vivado_session.py`
  Persistent Tcl process wrapper and the signoff oracle for contest-clock timing, route completeness, hold, pulse width, repair, checkpoint open/save, and physical optimization.
- RapidWright worker: `src/fpl26_agent/sessions/rw_worker_client.py` and `java/rw_worker/`
  Persistent Java worker over line-delimited JSON for checkpoint loading, feature extraction support, physical analysis, and local edit helpers.
- Feature extraction: `src/fpl26_agent/features/`
  Owns the evidence-first extraction flow shared by runtime measurement and the focused feature extraction benchmark. Vivado provides timing truth and validation; RapidWright provides bounded physical, routing, fanout, blocker, pressure, cross-group, and derived evidence hints.
- Validation: `src/fpl26_agent/validation/`
  Owns checkpoint lifecycle, fast gate, promotion gate, logical equivalence, recipe certificates, and rollback behavior.
- History and artifacts: `src/fpl26_agent/history/`
  Persist candidate, equivalence, recipe, and regression evidence. The benchmark adds per-scenario run artifacts.

## Control Flow

The primary runtime loop is `fpl26_agent.runtime.loop.run_optimizer_loop(...)`.

1. Build a `RunContext`.
2. Initialize the official checkpoint.
3. Load Vivado and RapidWright through `ToolStateTracker`.
4. Measure the current best design with `measure_current_best(...)`.
5. Build a `PlanningRequest`.
6. Ask an `ActionPlanner` for a `PlannerDecision`.
7. Validate the selected action and params through `ActionRegistry`.
8. Prepare and execute the registered action object.
9. Send mutated candidates to the promotion gate.
10. Restore or synchronize tool state after rejection or promotion.
11. Remeasure after promotion.
12. Return a `RuntimeRunResult` and write benchmark artifacts when run through the benchmark harness.

## Authority Boundaries

Vivado is the only authority for signoff timing and legality. RapidWright evidence can guide action choice or generate a candidate, but it is never final proof that a candidate is legal or faster.

The promotion gate is the only path that may make a candidate durable as the official output. Improvement without equivalence is failure, and equivalence without contest-clock Fmax improvement is also not a promoted optimization.

## LLM-Ready Shape

The repository is structured so a future LLM policy can implement `planning.ActionPlanner`. That planner would receive feature snapshots and registered action specs, then return a schema-checked `PlannerDecision`.

No current code implements live LLM calls. No planner may emit arbitrary Tcl, arbitrary RapidWright edits, or free-form ECO plans. All tool mutation must flow through registered action objects and deterministic recipes.

## Historical Material

Historical development docs live under `docs/legacy_development/`. The `tools/phase6` and `tools/phase7` directories are historical benchmark/tooling areas and should not be edited for current runtime cleanup.

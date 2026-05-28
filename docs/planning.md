# Planning

Planning is the policy seam. It decides whether to stop or which registered action to try next. It does not execute tools and does not own validation.

The planner package lives in `src/fpl26_agent/planning/`.

## Interfaces

`PlanningRequest` contains:

- iteration index
- optional benchmark and scenario IDs
- provider-backed compact `planning_context`
- compact `snapshot_summary`
- legacy feature snapshot for compatibility planners
- current metrics
- compact action specs from `ActionRegistry`
- previous attempts
- remaining time budget

`PlannedAction` contains:

- `action_id`
- params
- rationale
- source

`PlannerDecision` has one of three kinds:

- `action`
- `stop`
- `invalid`

`ActionPlanner` is a protocol with:

```python
choose(request: PlanningRequest) -> PlannerDecision
```

Planner implementations should be pure and easy to test. They should not import Vivado sessions, RapidWright clients, recipes, or benchmark tooling.

Normal planner requests receive executable action specs only. Metadata-only preset entries are for diagnostics and compatibility views, not for planner choice.

Feature projections are available through `FeatureProvider` and `fpl26_agent.features.views` for global features, path-group indexes, most-critical group data, one-group summaries, overlap summaries, pair overlap, and runtime scope. The runtime builds `PlanningRequest` objects from `MeasurementProvider`/`FeatureProvider` output where possible, while preserving the legacy `feature_snapshot` field for existing scripted planner behavior.

Default runtime planner requests include compact global, group-index, most-critical-group, and overlap-summary views when available. Raw generated Tcl is not part of default planning context; runtime-scope Tcl remains available only through the runtime-scope feature view.

Previous attempts are planner overlay data. Rejected and no-design-change attempts can update `PlanningRequest.previous_attempts`, `planning_context.previous_attempts`, and the legacy `feature_snapshot.global_context.previous_attempts` compatibility view without changing the lifecycle-derived design-feature cache identity.

## Planner Boundary Requests

`src/fpl26_agent/planner_boundary/` provides a narrow Python request layer for feature views and safe physopt proposals. `PlannerBoundaryDispatcher` accepts feature request objects such as `GetGlobalFeatures`, `ListPathGroups`, `GetMostCriticalGroupFeatures`, `GetPathGroupFeatures`, `GetOverlapSummary`, `GetOverlapFeatures`, and `GetRuntimeScope`.

Feature requests delegate to `FeatureGateway`, which delegates to `FeatureProvider`. Responses are compact `PlannerBoundaryResponse` envelopes with structured errors for invalid requests or unknown group IDs. Runtime-scope requests may expose generated Tcl needed for execution; ordinary feature responses do not expose raw/generated Tcl text.

Boundary physopt requests use `BoundaryPhysoptRequest(action_id, target, rationale, evidence_refs)` with a `PhysoptTarget` mode of `global`, `most_critical_group`, or `groups`. `ActionGateway` validates the selected action through `ActionRegistry`, requires an executable action tagged `physopt`, validates generated group IDs through `FeatureProvider`, and returns a typed `PlannedAction` without executing it. Boundary callers cannot provide raw Tcl, generated Tcl, Vivado path-group names, direct action params, checkpoint paths, or physopt directive/mode fields.

The general benchmark can drive this boundary directly with `controller: planner_boundary`. Feature-only scenarios dispatch feature requests through `FeatureGateway`; physopt scenarios dispatch a `BoundaryPhysoptRequest` through `ActionGateway`, then pass the resulting `PlannedAction` to the normal runtime loop. Scenario artifacts record a compact `boundary_request_trace` so group-ID provenance and registry validation are inspectable without treating benchmark code as an execution shortcut.

## Current Planners

`NullPlanner` always returns:

```text
kind=stop, reason=planner_no_action
```

`ScriptedPlanner` consumes a sequence of planned actions and returns one per call. When exhausted, it stops with `script_exhausted`. The benchmark uses it for deterministic smoke runs such as one `physopt.runtime` iteration.

The benchmark still accepts `current-policy` for compatibility naming. In the final runtime-loop path, a forced `current-policy` scenario with an explicit action is translated to a scripted compatibility action. There is no live deterministic admission/ranking module in production source after the cleanup.

## Future LLM Planner

A future LLM planner should implement `ActionPlanner`.

The safe integration point is:

1. Receive `PlanningRequest`.
2. Present a compact feature view or snapshot summary and `ActionSpec` list.
3. Ask the model for a bounded action choice.
4. Parse a structured response into `PlannerDecision`.
5. Let Python validate action ID and params against `ActionRegistry`.

This repository does not currently implement live LLM calls, an OpenRouter client, prompt templates, network policy, or JSON schemas. When added, remote LLM access must use OpenRouter with `OPENROUTER_API_KEY` and must not contact any other LLM service.

## Hard Boundary

No planner may emit:

- arbitrary Tcl
- generated path-group Tcl
- arbitrary RapidWright edit scripts
- direct checkpoint mutations
- new action IDs not present in the registry
- params that bypass the action schema

Candidate generation, repair, legality checks, timing, equivalence, and promotion stay deterministic and tool-driven.

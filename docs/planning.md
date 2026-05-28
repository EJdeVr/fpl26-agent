# Planning

Planning is the policy seam. It decides whether to stop or which registered action to try next. It does not execute tools and does not own validation.

The planner package lives in `src/fpl26_agent/planning/`.

## Interfaces

`PlanningRequest` contains:

- iteration index
- optional benchmark and scenario IDs
- feature snapshot or compact feature summary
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

Feature projections are available through `FeatureProvider` and `fpl26_agent.features.views` for global features, path-group indexes, most-critical group data, one-group summaries, overlap summaries, pair overlap, and runtime scope. The runtime still builds legacy `PlanningRequest` objects from the current measurement result; runtime-loop migration to consume the provider boundary directly is intentionally deferred.

## Planner Boundary Feature Requests

`src/fpl26_agent/planner_boundary/` provides a narrow Python request layer for feature views. `PlannerBoundaryDispatcher` accepts feature-only request objects such as `GetGlobalFeatures`, `ListPathGroups`, `GetMostCriticalGroupFeatures`, `GetPathGroupFeatures`, `GetOverlapSummary`, `GetOverlapFeatures`, and `GetRuntimeScope`.

The boundary delegates to `FeatureGateway`, which delegates to `FeatureProvider`. Responses are compact `PlannerBoundaryResponse` envelopes with structured errors for invalid requests or unknown group IDs. This package does not execute actions, translate physopt requests, validate action params, call Vivado/RapidWright directly, or add LLM JSON schemas. Runtime-scope requests may expose generated Tcl needed for execution; ordinary feature responses do not expose raw/generated Tcl text.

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

This repository does not currently implement live LLM calls, an OpenRouter client, prompt templates, network policy, JSON schemas, or planner-boundary action requests. When added, remote LLM access must use OpenRouter with `OPENROUTER_API_KEY` and must not contact any other LLM service.

## Hard Boundary

No planner may emit:

- arbitrary Tcl
- generated path-group Tcl
- arbitrary RapidWright edit scripts
- direct checkpoint mutations
- new action IDs not present in the registry
- params that bypass the action schema

Candidate generation, repair, legality checks, timing, equivalence, and promotion stay deterministic and tool-driven.

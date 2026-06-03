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
- compact prompt-level previous attempts
- remaining time budget

When runtime stop policies are active, `planning_context` also contains a nested
`runtime_stop_policy` object with `attempts_since_last_promotion`,
`no_promotion_attempt_limit`, and `is_last_no_promotion_attempt`. This is a
planner hint only; the runtime loop enforces wall-clock and no-promotion stops.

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

Feature projections are available through `FeatureProvider` and `fpl26_agent.features.views` for global features, path-group indexes, most-critical group data, one-group summaries, overlap summaries, pair overlap, group-local route-utilization features, and runtime scope. The runtime builds `PlanningRequest` objects from `MeasurementProvider`/`FeatureProvider` output where possible, while preserving the legacy `feature_snapshot` field for existing scripted planner behavior.

Default runtime planner requests include compact global, group-index, most-critical-group, and overlap-summary views when available. Raw generated Tcl is not part of default planning context; runtime-scope Tcl remains available only through the runtime-scope feature view.

`get_global_features()` returns only current-design global context useful for planner decisions. It intentionally excludes schema names, benchmark/checkpoint identifiers, previous attempts, full-design route pressure, global fanout, and sampled critical-path distribution. The current shape is:

```json
{
  "implementation_state": "fully_placed_and_routed",
  "clocking": {
    "target_clock": "clk_fpl26contest",
    "clock_period_ns": 1.538,
    "single_clock_domain_only": true
  },
  "timing": {
    "setup": {
      "wns_ns": -14.453,
      "tns_ns": -107548.719,
      "num_failing_endpoints": 27003
    },
    "hold": {
      "whs_ns": 0.012,
      "ths_ns": 0.0,
      "num_failing_endpoints": 0
    }
  },
  "design_size": {
    "cell_count": 120000,
    "net_count": 180000,
    "used": {
      "lut": 45000,
      "ff": 60000,
      "bram": 80,
      "dsp": 120,
      "uram": 0
    },
    "utilization_fraction": {
      "lut": 0.8459,
      "ff": 0.5639,
      "bram": 0.5714,
      "dsp": 0.5455,
      "uram": null
    }
  }
}
```

The `design_size` block is lazy provider data: it is requested from the RapidWright worker only when `get_global_features()` is called, validated against the current checkpoint identity, and cached by lifecycle-derived design state. Full device resource counts are not exposed to the planner; only utilization fractions are. A utilization value of `0.0042` means 0.42% of that resource class is used.

Previous attempts are planner history data, not global design facts. `PlanningRequest.previous_attempts` carries compact prompt-level records built from existing candidate/action/provenance data, including rejected and no-design-change attempts. The older feature-provider attempt overlay remains separate for feature/global-context compatibility and must not replace current-design feature views with rejected after-state data.

## Planner Boundary Requests

`src/fpl26_agent/planner_boundary/` provides a narrow Python request layer for feature views and safe physopt proposals. `PlannerBoundaryDispatcher` accepts feature request objects such as `GetGlobalFeatures`, `ListPathGroups`, `GetMostCriticalGroupFeatures`, `GetPathGroupFeatures`, `GetOverlapSummaryWithGroupContext`, `GetOverlapFeatures`, `GetRoutePressureFeatures`, and `GetRuntimeScope`.

Feature requests delegate to `FeatureGateway`, which delegates to `FeatureProvider`. Responses are compact `PlannerBoundaryResponse` envelopes with structured errors for invalid requests or unknown group IDs. Runtime-scope requests may expose generated Tcl needed for execution; ordinary feature responses do not expose raw/generated Tcl text.

`GetRoutePressureFeatures` is group-only despite the historical name. It requires a candidate group ID, expands that group's cell bbox by 3 tiles by default, and returns local routed-PIP utilization for the expanded bbox actually used in the calculation. The feature does not expose full-design route pressure, labels, definitions, status booleans, source metadata, cache metadata, original bboxes, expansion settings, top-region lists, or per-window net names. The LLM-facing payload is exactly:

```json
{
  "candidate_group_id": "PG_AUTO_0",
  "route_utilization_bbox_tiles": {
    "xmin": 385,
    "xmax": 524,
    "ymin": 272,
    "ymax": 327
  },
  "routing_pip_utilization": {
    "available_pip_count": 1200000,
    "used_pip_count": 68000,
    "used_pip_fraction": 0.056667,
    "unique_routed_net_count": 4200
  },
  "sliding_window_pip_utilization": {
    "window_size_tiles": {
      "width": 20,
      "height": 20
    },
    "window_count": 6800,
    "used_pip_fraction": {
      "min": 0.0042,
      "median": 0.0381,
      "p90": 0.0814,
      "max": 0.1332
    }
  }
}
```

Fractions are unit fractions, not percentages. Window statistics include every valid sliding window in the route-utilization bbox, including windows with zero used PIPs.

Boundary physopt requests use `BoundaryPhysoptRequest(action_id, target, options, rationale, evidence_refs)` with `action_id="physopt.design"` and a `PhysoptTarget` mode of `global`, `most_critical_group`, or `groups`. `options` may be empty for plain `phys_opt_design` or contain any unique combination of `routing_opt`, `critical_pin_opt`, `hold_fix`, `aggressive_hold_fix`, `clock_opt`, `restruct_opt`, `placement_opt`, and `critical_cell_opt`. `ActionGateway` validates the action through `ActionRegistry`, validates options, validates generated group IDs through `FeatureProvider`, and returns a typed `PlannedAction` without executing it. Boundary callers cannot provide raw Tcl, generated Tcl, Vivado path-group names, direct action params, checkpoint paths, or physopt directive/mode fields.

The general benchmark can drive this boundary directly with `controller: planner_boundary`. Feature-only scenarios dispatch feature requests through `FeatureGateway`; physopt scenarios dispatch a `BoundaryPhysoptRequest` through `ActionGateway`, then pass the resulting `PlannedAction` to the normal runtime loop. Scenario artifacts record a compact `boundary_request_trace` so group-ID provenance and registry validation are inspectable without treating benchmark code as an execution shortcut.

## Current Planners

`NullPlanner` always returns:

```text
kind=stop, reason=planner_no_action
```

`ScriptedPlanner` consumes a sequence of planned actions and returns one per call. When exhausted, it stops with `script_exhausted`. The benchmark uses it for deterministic smoke runs such as one `physopt.design` iteration.

The benchmark still accepts `current-policy` for compatibility naming. In the final runtime-loop path, a forced `current-policy` scenario with an explicit action is translated to a scripted compatibility action. There is no live deterministic admission/ranking module in production source after the cleanup.

## LLM Planner

`LlmPlanner` implements `ActionPlanner` for the LLM control seam. It gathers compact planner-boundary feature payloads, renders the deterministic prompt, calls a configured backend, decodes one strict JSON intent, optionally handles a bounded extra-feature request round, and dispatches final action intents through `ActionGateway`.

The safe integration point is:

1. Receive `PlanningRequest`.
2. Require `PlanningRequest.feature_provider`.
3. Gather compact boundary features through `PlannerBoundaryDispatcher`.
4. Present the prompt and allowed JSON response union to the backend.
5. Decode a strict intent into Python objects.
6. Let `ActionGateway` and `ActionRegistry` validate action IDs and params.
7. Return a normal `PlannerDecision`.

The LLM does not receive planner-boundary method authority. It returns JSON only. Python owns feature requests, action validation, runtime execution, and promotion. The benchmark CLI can select the planner with `--planner llm-manual` or `--planner llm-codex`; that wiring constructs the backend and `LlmPlanner`, while the planner class remains production code under `src/fpl26_agent`. When remote LLM access is added, it must use OpenRouter with `OPENROUTER_API_KEY` and must not contact any other LLM service.

## Hard Boundary

No planner may emit:

- arbitrary Tcl
- generated path-group Tcl
- arbitrary RapidWright edit scripts
- direct checkpoint mutations
- new action IDs not present in the registry
- params that bypass the action schema

Candidate generation, repair, legality checks, timing, equivalence, and promotion stay deterministic and tool-driven.

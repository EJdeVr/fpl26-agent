# Action Registry

The action registry is the contract between planners and executable tool behavior. It lives in `src/fpl26_agent/actions/`.

Planners may choose only action IDs that are present in the registry. The runtime loop validates the action ID and parameters before tool state is marked dirty or any Vivado/RapidWright mutation can occur.

## Core Types

`ActionSpec` describes an action:

- `action_id`
- display name and description
- JSON-schema-like `params_schema`
- `ActionToolContract`
- required equivalence mode
- estimated runtime
- tags
- optional preset reference
- whether the action has an executable runtime wrapper

`ActionToolContract` describes tool interaction:

- whether Vivado is required
- whether RapidWright is required
- whether Vivado may be mutated
- whether RapidWright may be mutated
- where the candidate checkpoint comes from

`Action` is the executable protocol:

- `spec`
- `tool_contract`
- `prepare(...) -> PreparedAction`
- `execute(...) -> ActionExecutionResult`

`PreparedAction` stores normalized params, a stable attempt key, planner rationale, and metadata. `ActionExecutionResult` reports whether a candidate was mutated, where it was written, action evidence, provenance, normalized params, and any failure reason.

## Default Registry

`build_default_action_registry(...)` builds registry entries from:

- first-class physopt specs and executable action objects
- action preset metadata loaded by `src/fpl26_agent/actions/presets.py`

By default, planner-visible registry specs are executable-only. Pass `include_metadata_only=True` only for diagnostics or compatibility views that need to inspect configured presets without making them selectable by planners.

## Current Executable Actions

The runtime loop can execute:

- `physopt.runtime`
- `physopt.explore`
- `physopt.routing_opt`
- `physopt.critical_pin_opt`
- `physopt.hold_fix`
- `physopt.aggressive_hold_fix`
- `physopt.clock_opt`
- `physopt.restruct_opt`
- `physopt.placement_opt`
- `physopt.critical_cell_opt`

All are Vivado-only physical-optimization actions implemented by `PhysOptAction`. They wrap `PhysoptPortfolioRecipe` rather than duplicating Tcl behavior. `physopt.runtime` and `physopt.explore` are legacy aliases for routing-only and placement+routing physopt.

Path groups are optional. With no path-group params, the recipe runs global `phys_opt_design <directive>`. Use `target_path_group_ids` for generated candidate group IDs from the current evidence-first `candidate_path_group_snapshot`; use `vivado_path_groups` for existing Vivado path group names. These two fields are mutually exclusive. Planner-supplied Tcl is never execution authority; when present as provenance, it must match the deterministic command for the selected directive and path-group scope.

The external planner boundary is stricter than this internal schema. `planner_boundary.ActionGateway` accepts only registered executable physopt actions plus target modes of `global`, `most_critical_group`, or explicit generated group IDs. It does not expose `vivado_path_groups`, `vivado_tcl`, `physopt_mode`, `physopt_directive`, arbitrary params, or checkpoint paths. Internal/manual paths can still use the registry schema directly when they are already inside trusted runtime code.

Other configured presets may exist as metadata-only entries when requested explicitly. They are not exposed to planners by default, and `registry.get_action(action_id)` raises for unsupported metadata-only actions.

## Adding A New Action

To add an action without changing the loop:

1. Add or verify a preset in `configs/action_presets.yaml`.
2. Add an `ActionSpec` with a strict enough `params_schema`.
3. Define the correct `ActionToolContract`.
4. Implement an `Action` wrapper that delegates to an existing deterministic recipe or a new recipe.
5. Return `ActionExecutionResult` with provenance/evidence and candidate path.
6. Register the executable action in `build_default_action_registry(...)`.
7. Add focused tests for spec validation, params validation, prepare/execute behavior, and runtime-loop dispatch.
8. Prove the benchmark still passes.

Do not add action-specific branches to `runtime.loop` unless the branch is truly generic runtime behavior. Action-specific planning, normalization, tool calls, and diagnostics belong in the action or recipe module.

## LLM Safety

Future LLM policy must consume registry specs and return only registered action IDs with schema-valid params. It must not invent Tcl, generated path-group Tcl, arbitrary RapidWright edits, or new action families at runtime.

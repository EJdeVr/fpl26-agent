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
- optional legacy preset reference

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
- phase-free preset metadata from `configs/action_presets.yaml` through `policy/action_catalog.py`

The policy catalog is now only a preset metadata bridge. It does not carry implementation stages or runtime admission gates.

## Current Executable Actions

The runtime loop can execute:

- `physopt.runtime`
- `physopt.explore`

Both are Vivado-only physical-optimization actions implemented by `PhysOptAction`. They wrap `PhysoptPortfolioRecipe` rather than duplicating Tcl behavior. Empty planner params are normalized by merging the configured preset params. The action computes a stable attempt key from action ID plus effective params.

Other registered actions may exist as metadata-only entries. They are visible to planners and traces, but `registry.get_action(action_id)` raises for unsupported metadata-only actions, and the runtime loop fails before tool mutation.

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

Future LLM policy must consume registry specs and return only registered action IDs with schema-valid params. It must not invent Tcl, arbitrary RapidWright edits, or new action families at runtime.

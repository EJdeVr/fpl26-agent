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

- `physopt.design`
- `physopt.directive`
- `local.replace`
- `load.split`
- `hardblock.lut_ff_clone`
- `hardblock.neighbour_repair`
- `detour.move_menu`
- `route.region_repair`
- `hardblock.interface_reroute`

`physopt.design` is a Vivado-only physical-optimization action implemented by `PhysOptAction`. It wraps `PhysoptPortfolioRecipe` rather than duplicating Tcl behavior.

`physopt_options` is an optional unique list of Vivado `phys_opt_design` option names. Supported names are `routing_opt`, `critical_pin_opt`, `hold_fix`, `aggressive_hold_fix`, `clock_opt`, `restruct_opt`, `placement_opt`, and `critical_cell_opt`. The list may be empty, which runs plain `phys_opt_design`. Combining options is allowed; the recipe maps names deterministically to Vivado switches in the supplied order.

Path groups are optional. With no path-group params, the recipe runs global `phys_opt_design` plus the selected options. Use `target_path_group_ids` for generated candidate group IDs from the current evidence-first `candidate_path_group_snapshot`. Planner-supplied Tcl and arbitrary Vivado path-group names are never execution authority.

`temporary_setup_wns_target_ns` is an optional per-call aggressiveness knob. When supplied, the recipe computes a temporary contest-clock period from the current measured contest-clock period and WNS, reissues the contest clock constraint before `phys_opt_design`, restores the original clock constraint immediately after `phys_opt_design`, and only then records after-timing and writes the candidate checkpoint. The recorded global and path-group before/after timing remains in the original absolute constraint sense. The value must be between `-20.0` and `0.0` ns.

If the planner omits `temporary_setup_wns_target_ns` and the measured contest-clock setup WNS is already positive, physopt recipes automatically use `-0.2` ns as the effective temporary target. Provenance records `temporary_setup_wns_target_effective_ns` and `temporary_setup_wns_target_source`, where the source is `planner_requested`, `auto_positive_wns_default`, or `none`.

The external planner boundary accepts only `physopt.design` plus target modes of `global`, `most_critical_group`, or explicit generated group IDs. `ActionGateway` validates generated group IDs through `FeatureProvider`, validates options against the allowed list, and returns a `PlannedAction` for the normal runtime loop. It does not expose raw Tcl, generated Tcl, arbitrary params, checkpoint paths, or Vivado path-group names.

`physopt.directive` is a separate Vivado-only action for AMD directive flows. It wraps `PhysoptDirectiveRecipe` and always runs exactly `phys_opt_design -directive <Directive>`. Directives are case-sensitive and limited to `Default`, `Explore`, `AggressiveExplore`, `ExploreWithHoldFix`, `ExploreWithAggressiveHoldFix`, `AddRetime`, `AlternateFlowWithRetiming`, `AlternateReplication`, `AggressiveFanoutOpt`, and `RuntimeOptimized`. It does not accept `physopt_options`, path groups, raw Tcl, generated Tcl, or arbitrary Vivado args.

`physopt.directive` also accepts `temporary_setup_wns_target_ns`; the temporary clock wrapper is outside the directive command, so the Vivado command remains exactly `phys_opt_design -directive <Directive>` and does not mix directive mode with other Vivado args.

The external planner boundary exposes `physopt.directive` through `propose_physopt_directive` / `BoundaryPhysoptDirectiveRequest`. `ActionGateway` validates the directive through `ActionRegistry` and returns a `PlannedAction` for the normal runtime loop. Directive requests have no target field because Vivado directive mode is intentionally not mixed with option or path-group arguments.

The local physical custom actions are executable registry entries backed by deterministic recipe modules. They use RapidWright only for planning or bounded checkpoint edits according to each recipe contract, then let Vivado perform route/place repair and timing checks. `route.region_repair` and `hardblock.interface_reroute` are route-only recipes: RapidWright plans exact ripup nets from selected path groups, Vivado unroutes and reroutes them, and recipe provenance uses `EquivalenceMode.NOT_RUN` with `equivalence_required=false`.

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

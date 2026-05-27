Prompt 11

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

## Objective

Make the runtime/controller physopt path use the new generated hourglass path
groups from the feature snapshot.

This prompt corresponds to Seam 11 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

The runtime must keep accepting planner-selected `target_path_group_ids` as
before, resolve those IDs to generated Vivado path-group Tcl from the current
`candidate_path_group_snapshot`, create those path groups immediately before
`phys_opt_design`, run the requested scoped physopt command, collect local timing
diagnostics, and clean up the temporary generated path groups afterward.

Do not implement old-code cleanup in this prompt. Do not change path-group
creation itself except for small contract adaptations needed by the runtime
consumer.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, benchmark expectations, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 11 as this prompt's implementation boundary. Seam 12 cleanup is
    explicitly out of scope.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for generated path-group meaning, normal and no-through Tcl
    shape, metadata, and non-mutating discovery constraints.
- `docs/feature_extraction_reimplementation/prompts/prompt_6_generated_tcl_cheap_resolution.md`
  - Generated Tcl and cheap object-resolution contract.
- `docs/feature_extraction_reimplementation/prompts/prompt_10_feature_snapshot_artifact_integration.md`
  - Current feature snapshot/artifact integration contract that runtime must
    consume.
- `docs/runtime_loop.md`
  - Runtime loop behavior, measurement flow, planner/action dispatch, candidate
    ownership, and persistent session expectations.
- `docs/action_registry.md`
  - Planner/action schema boundary and `target_path_group_ids` semantics.
- `src/fpl26_agent/actions/physopt.py`
  - Action parameter schema for `target_path_group_ids`, `vivado_path_groups`,
    and `vivado_tcl`.
- `src/fpl26_agent/recipes/physopt_portfolio.py`
  - Main recipe integration owner. Look for `resolve_selected_candidate_groups`,
    `SelectedCandidatePathGroup`, generated path-group validation, path-group
    name selection, provenance scope data, and command construction.
- `src/fpl26_agent/sessions/vivado_session.py`
  - Vivado script generation and execution for candidate-group scoped
    `phys_opt_design`. Look for `run_physopt_design`,
    `_candidate_physopt_script`, local timing collection, Tcl snippet
    validation, and cleanup handling.
- `src/fpl26_agent/validation/recipe_certificates.py`
  - Recipe provenance validator for physopt scope data.
- `schemas/recipe_provenance.schema.json`
  - Golden schema for physopt provenance.
- `src/fpl26_agent/planning/scripted.py`
  - Scripted planner defaulting to the current most critical candidate group.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - `--exercise-physopt-integration` smoke path and artifact checks.
- Focused tests:
  - `tests/unit/test_physopt_portfolio.py`
  - `tests/unit/test_vivado_session.py`
  - `tests/unit/test_runtime_loop_fake.py`
  - `tests/unit/test_physopt_action.py`
  - `tests/unit/test_action_registry.py`
  - `tests/golden/test_recipe_provenance_schema.py`

If Prompts 1 through 10 have not been implemented in the codebase, stop and
report that this prompt is blocked by the prompt sequence. Do not quietly
implement those earlier seams inside Prompt 11.

## Current Behavior To Replace

The current physopt controller path still assumes the old exact-selector model:

```text
target_path_group_ids -> exact selector -> old path-group validation result
```

Known old assumptions to remove from the generated-candidate runtime path:

- selected groups must have `group_kind = exact_startpoint_to_endpoint`
- selected groups must have old selector validation collected
- selected groups must have old `path_group_validation_export`
- generated group Tcl must be a single-line exact `group_path -from ... -to ...`
- generated group Tcl must use `fpl26_feature_resolve_exact_pin`
- generated Vivado path-group names are always the same as candidate IDs
- cleanup can be reconstructed from one exact startpoint and endpoint

Keep old exact-selector compatibility only where it is still actively used
before the cleanup prompt. The new production runtime path must consume the new
hourglass group metadata and generated Tcl.

## Final Design Context

The generated path-group abstraction is:

```text
PG_AUTO_i =
    bounded launch frontier
  + small central seed-path signature set
  + bounded capture frontier
```

Normal generated groups use:

```text
-from
-through
-to
```

If the central signature set contains more than one object, repeated
same-name `group_path` commands implement OR semantics:

```tcl
foreach sig $central_signature_set_i {
  group_path -name PG_AUTO_i \
    -from    $launch_frontier_i \
    -through $sig \
    -to      $capture_frontier_i
}
```

This means:

```text
paths through sig0 OR sig1 OR sig2
```

There is one rare no-through fallback. If no meaningful `-through` object can be
resolved from the seed path, the group is:

```tcl
group_path -name PG_AUTO_i \
  -from $seed_sp \
  -to   $seed_ep
```

and metadata marks:

```text
no_through_fallback = true
group_kind = exact_seed_boundary
central_signature_count = 0
```

No side is ever omitted. Normal groups have non-empty `FROM`, `TO`, and every
`THROUGH` object resolved. No-through fallback groups have non-empty `FROM` and
`TO`.

Path-group discovery must remain non-mutating:

- no temporary `set_false_path`
- no active `group_path` objects during discovery
- no DCP reopen/reload solely for path-group creation

Runtime physopt may create generated `group_path` objects immediately before
the selected `phys_opt_design` call, because that is the action being executed,
not discovery masking. These runtime-created path groups should be cleaned up
after the physopt attempt so they do not become persistent design state.

## Runtime Contract

The planner/action interface remains:

```text
target_path_group_ids = [candidate_group_id, ...]
```

These are planner-facing candidate group IDs from the current feature snapshot.
Do not make planners supply arbitrary Tcl or generated group creation scripts.

For each selected candidate ID, resolve the current snapshot group and consume:

```text
candidate_group_id
generated_vivado_path_group_name
group_kind
launch_frontier
capture_frontier
central_signature_type
central_signature_names
central_signature_count
no_through_fallback
generated group creation Tcl
generated group cleanup Tcl or enough metadata to build exact cleanup Tcl
cheap object-resolution status
```

`candidate_group_id` is the planner/action selection key.
`generated_vivado_path_group_name` is the name that must be passed to Vivado
`phys_opt_design -path_groups`.

If earlier prompts still guarantee these two strings are equal, preserving that
is fine. Do not hard-code equality unless the new snapshot contract explicitly
requires it. The runtime should use `generated_vivado_path_group_name` for the
Vivado path group and keep `candidate_group_id` for planner provenance,
per-group reports, local timing records, and attempt history.

For generated-candidate scopes:

```text
target_candidate_group_ids = selected candidate IDs
path_group_names = generated Vivado path-group names
path_group_source = generated_candidate
```

For existing Vivado path-group scopes, preserve the existing behavior:

```text
vivado_path_groups = planner-supplied existing Vivado path group names
path_group_source = vivado_existing
```

The two scopes remain mutually exclusive.

`vivado_tcl`, when present as an action parameter, remains provenance only. It
must match the deterministic `phys_opt_design` command for the selected
directive and path-group scope. It must not become the authority for generated
group creation.

## Implementation Guidance

Keep changes narrowly scoped to the runtime consumer of generated path groups.

Likely changes:

- `src/fpl26_agent/recipes/physopt_portfolio.py`
  - Update `resolve_selected_candidate_groups` to accept new normal hourglass
    groups and no-through fallback groups.
  - Stop requiring old exact selector validation and old
    `path_group_validation_export` for the new generated-candidate path.
  - Resolve each selected group from the current `candidate_path_group_snapshot`
    and its new creation/resolution metadata.
  - Validate that the selected group has successful cheap resolution metadata,
    generated create Tcl, and generated cleanup Tcl or sufficient structured
    metadata to build cleanup Tcl.
  - Build selected-group records from the generated Tcl instead of
    reconstructing a single exact `-from/-to` command.
  - Use generated Vivado path-group names as the `path_group_names` passed to
    `phys_opt_design`.
  - Preserve `target_candidate_group_ids` as the selected planner IDs.
  - Update `selected_group_validation` or replace its old fields with metadata
    that reflects cheap resolution and group creation, not old report-timing
    validation.
- `src/fpl26_agent/sessions/vivado_session.py`
  - Allow selected generated group creation and cleanup to be command blocks or
    structured command lists when a group needs multiple `group_path` calls.
  - Validate command blocks as trusted generated path-group Tcl, not arbitrary
    planner Tcl.
  - Create all selected generated path groups before local timing and
    `phys_opt_design`.
  - Run `phys_opt_design <directive> -path_groups {<generated names>}`.
  - Continue collecting local before/after timing with `get_timing_paths -group`
    and `report_timing -group` for the selected generated group names. This is
    runtime action diagnostics, not production extraction validation.
  - Clean up the generated path groups after the action attempt, matching the
    generated group predicate. Do not use `set_false_path`.
- `src/fpl26_agent/actions/physopt.py`
  - Keep planner-facing params strict. Do not add arbitrary Tcl authority.
  - Adjust the `target_path_group_ids` pattern only if earlier prompts changed
    the actual candidate ID contract; otherwise preserve the existing stable ID
    shape.
- `src/fpl26_agent/validation/recipe_certificates.py`
  - Update physopt provenance validation so generated-candidate scopes can carry
    command blocks and, if applicable, distinct candidate IDs and Vivado group
    names.
  - Keep validating that generated-candidate scopes have both selected IDs and
    generated path-group creation/cleanup commands.
- `schemas/recipe_provenance.schema.json`
  - Update only if the provenance contract changes. Keep schema coverage for
    generated group commands and cleanup commands.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Update the physopt integration smoke expectations to inspect the new
    generated group Tcl shape and selected group metadata.
- `docs/runtime_loop.md`, `docs/action_registry.md`, or `docs/artifacts.md`
  - Update only if this prompt changes user-facing runtime/action/artifact
    contracts.

Do not move path-group construction into the action recipe. The recipe should
consume generated predicates and Tcl produced by feature extraction. It may
validate and execute that generated Tcl, but it should not rediscover frontiers,
reselect signatures, or run the seed-pool algorithm.

## Generated Tcl Safety Requirements

Generated path-group creation may no longer be one single `group_path` command.
Normal groups may need:

```text
set <FROM collection>
set <TO collection>
set <THROUGH collection>
one or more group_path -name ... -from ... -through ... -to ...
```

No-through fallback groups may need:

```text
set <FROM collection>
set <TO collection>
group_path -name ... -from ... -to ...
```

The runtime should accept this as trusted generated Tcl only if it came from the
feature extraction path-group renderer and passed cheap resolution.

Do not accept planner-supplied creation scripts.

Do not allow generated group command blocks to contain unrelated commands such
as:

```text
set_false_path
open_checkpoint
read_checkpoint
write_checkpoint
source
exec
file delete
phys_opt_design
```

Use a structured representation when practical, for example separate create and
cleanup blocks per selected group. If strings are kept for backward-compatible
provenance fields, update validators to understand that a string can be a safe
multi-line generated block rather than a single command.

Before changing cleanup behavior, verify the exact Vivado `group_path` /
`group_path -default` semantics in local or official AMD documentation. Cleanup
must target the generated path-group predicate and must not clear unrelated
timing exceptions or constraints. Never use `set_false_path` or `reset_path` for
runtime group cleanup.

## Error Handling

For a selected generated candidate group, fail before Vivado mutation when:

- the selected ID is absent from the current candidate snapshot
- the group metadata is missing required frontier/signature fields
- the group kind is neither a supported hourglass group nor
  `exact_seed_boundary`
- normal group creation lacks `-through` Tcl or resolved through objects
- no-through fallback is not explicitly marked
- generated create Tcl is missing
- generated cleanup Tcl is missing and cannot be built from structured metadata
- cheap resolution metadata says the emitted objects did not resolve
- the group width exceeds `MAX_GROUP_WIDTH`
- the selected group is an exact duplicate of another selected group
- action params include both `target_path_group_ids` and `vivado_path_groups`

During the Vivado action, propagate failures with useful reason codes for:

- group creation failure
- local timing before failure
- `phys_opt_design` failure
- local timing after failure
- cleanup failure

Do not hide a failed cleanup. The existing provenance and smoke tests expect
cleanup success to be visible.

## Out Of Scope

Do not implement:

- new path-group creation algorithms
- seed-pool export, central signature selection, or frontier admission changes
- feature snapshot schema redesign beyond fields needed by runtime consumption
- deleting old exact-selector code or config fields
- broad action registry refactors
- new planner logic beyond preserving current `target_path_group_ids`
  selection
- arbitrary Tcl execution selected by an LLM or scripted planner
- DCP loading/reloading changes beyond existing action execution behavior
- promotion-gate policy changes

The existing recipe may still open the scratch checkpoint when its current
execution contract requires it. This prompt must not introduce any additional
DCP reopen solely to support path-group creation.

## Internet And Documentation

Internet usage is allowed. Use online documentation, upstream source references,
local API references, or official AMD/Vivado documentation whenever useful.

If you change Tcl behavior involving `group_path`, `group_path -default`,
`get_path_groups`, `get_timing_paths -group`, or `phys_opt_design -path_groups`,
verify exact command semantics before implementation. Do not rely on memory for
Vivado behavior.

## Testing And Benchmark Requirements

Do not run the full benchmark portfolio. Use focused tests and one small
feature-extraction physopt smoke.

Required focused tests:

- `resolve_selected_candidate_groups` accepts a normal hourglass group with
  one central signature.
- `resolve_selected_candidate_groups` accepts a normal hourglass group with
  three central signatures and generated multi-command Tcl.
- `resolve_selected_candidate_groups` accepts an explicitly marked
  no-through fallback group.
- selected candidate IDs can differ from generated Vivado group names if the
  snapshot contract allows that.
- old exact-selector fixtures still pass if compatibility is intentionally kept.
- invalid generated groups fail before Vivado mutation.
- `VivadoSession.run_physopt_design` creates generated groups, uses generated
  group names in `phys_opt_design -path_groups`, collects local timing for the
  selected groups, and runs cleanup.
- recipe provenance validation accepts the new generated group command contract.
- existing runtime loop fake tests pass with the new feature snapshot shape.

Suggested focused command:

```powershell
python -m pytest `
  tests/unit/test_physopt_portfolio.py `
  tests/unit/test_vivado_session.py `
  tests/unit/test_runtime_loop_fake.py `
  tests/unit/test_physopt_action.py `
  tests/unit/test_action_registry.py `
  tests/golden/test_recipe_provenance_schema.py `
  -q
```

Then run one small feature extraction benchmark with physopt integration
enabled. Prefer one of:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --exercise-physopt-integration `
  --physopt-action physopt.runtime `
  --output-dir tools\feature_extraction\outputs\prompt_11_physopt_integration
```

or:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --exercise-physopt-integration `
  --physopt-action physopt.runtime `
  --output-dir tools\feature_extraction\outputs\prompt_11_physopt_integration
```

For real benchmark runs in this workspace, follow `AGENTS.md`: request
outside-sandbox execution when Vivado or Java/RapidWright must start.

Inspect the benchmark artifacts, not just the exit code. Success requires:

- `physopt_integration_smoke.json` exists and reports `status = succeeded`
- selected `target_path_group_ids` are candidate IDs from the feature snapshot
- `physopt_command` includes `-path_groups` with the generated Vivado group
  names
- `group_path_commands` contain the generated hourglass Tcl:
  - normal groups include `-from`, `-through`, and `-to`
  - multi-signature groups create repeated same-name `group_path` predicates or
    use the generated renderer's equivalent safe structure
  - no-through fallback groups omit `-through` only when explicitly marked
- `cleanup_group_path_commands` are present and cleanup succeeded
- local before/after timing records are present for selected generated groups
- no temporary `set_false_path` appears in runtime group creation or cleanup
- no DCP reopen/reload was introduced solely for path-group creation
- post-physopt feature extraction still produces a valid feature snapshot

A regression includes:

- planner-selected group IDs no longer resolve to generated groups
- recipe still requires old exact selector validation for new groups
- recipe still requires old `path_group_validation_export` for new groups
- single-line exact `-from/-to` assumptions reject valid hourglass groups
- generated group names are confused with candidate IDs in Vivado calls
- multi-signature groups are silently collapsed to one signature
- no-through fallback groups cannot be selected
- cleanup is skipped or unreported
- arbitrary planner Tcl becomes execution authority

## Handling Failures

Do not delete failing tests, checks, or benchmark validations merely to make the
run pass.

Rewrite a check only when:

- it asserts old behavior that has intentionally changed
- the new intended behavior is documented in this prompt or `context.md`
- the rewritten check gives equivalent or better coverage
- the final summary explains why the rewrite was correct

Remove a check only when:

- it is obsolete
- it no longer corresponds to a valid requirement
- replacement coverage exists where appropriate
- the final summary explains why removal was correct

Benchmark failures must be investigated. Do not ignore failures that affect
selected generated path groups, physopt scoped execution, cleanup, provenance, or
post-physopt feature extraction.

## Completion Criteria

Finish only when:

- planners can still select candidate groups through `target_path_group_ids`
- selected IDs resolve to generated hourglass or no-through fallback path groups
  from the current feature snapshot
- generated group creation Tcl is executed immediately before scoped physopt
- `phys_opt_design -path_groups` uses generated Vivado group names
- multi-signature groups and no-through fallback groups work
- old exact selector validation and old path-group validation are not required
  for new generated groups
- generated group cleanup runs and is visible in provenance
- recipe certificates and schemas accept the new generated group command
  contract
- focused runtime/action/session/provenance tests pass
- a one-DCP feature extraction benchmark with `--exercise-physopt-integration`
  passes, or a real-tool environment blocker is clearly documented with all
  non-real-tool checks run
- output artifacts, logs, and timeline were inspected for correctness
- no known prompt-related regression remains unexplained
- no stale TODOs remain in implemented code paths
- the final response summarizes what changed, how it was verified, what
  external docs or sources were used, and what remains intentionally deferred

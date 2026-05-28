Prompt 11

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Make the runtime/controller path use the new generated path groups from the
feature snapshot.

This prompt corresponds to Seam 11 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

The controller should keep selecting candidate group IDs as before, but a
selected candidate ID must now resolve to the generated Vivado `group_path` Tcl
for the new predicate shape:

```text
critical_path_branch_cluster -> generated -from/-through/-to path group
exact_seed_boundary          -> generated -from/-to path group
```

This is the runtime and physopt recipe integration seam. It consumes the
production feature snapshot shape from Prompt 10. Do not rebuild path-group
creation, RapidWright branch extraction, Tcl rendering, or feature snapshot
generation here except for small compatibility adapters required by this seam.
Cleanup of unused old exact-selector code belongs to Seam 12.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, planner boundaries, Vivado
    benchmark expectations, checkpoint ownership, and test maintenance policy.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 11 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for seed-only group membership, final group kinds,
    generated Tcl, metadata, sanity checks, and out-of-scope behavior.
- `src/fpl26_agent/recipes/physopt_portfolio.py`
  - Current physopt recipe, parameter normalization, selected group resolution,
    old exact-selector validation, generated group Tcl validation, provenance,
    and scope digest behavior.
- `src/fpl26_agent/sessions/vivado_session.py`
  - `run_physopt_design(...)`, candidate-group physopt Tcl script generation,
    `group_path_commands`, `cleanup_group_path_commands`, local timing reports,
    path-group name validation, and Tcl snippet validation.
- `src/fpl26_agent/actions/physopt.py`
  - Action parameter schema and how planner params become recipe requests.
- `src/fpl26_agent/planning/scripted.py`
  - Default selection of `current_most_critical_group_id` for scripted
    `physopt.runtime` and `physopt.explore` actions.
- `src/fpl26_agent/runtime/loop.py`
  - Runtime loop action preparation, execution, candidate recording,
    promotion/rejection, and remeasurement flow.
- `src/fpl26_agent/validation/recipe_certificates.py`
  - Recipe certificate validation for physopt provenance and path-group command
    expectations.
- `src/fpl26_agent/features/extraction.py`
  - `FeatureEvidenceExtractionResult` and how the runtime measurement exposes
    the feature snapshot and path-group artifacts after Prompt 10.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Generated group Tcl and cheap-resolution artifact shape from Prompt 7 or
    its Prompt 10 production integration.
- `src/fpl26_agent/features/path_group_creation.py`
  - Generated group model, group names, candidate IDs, fallback markers,
    `emit_through`, covered seed metadata, and serialization from earlier
    prompts.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - `--exercise-physopt-integration` smoke path, current-most-critical group
    lookup, and artifact inspection.

If the Prompt 1-10 implementation files are absent or the new production
feature snapshot does not yet include generated path groups, report that the
prompt sequence is out of order instead of quietly reimplementing earlier seams
inside this prompt.

Useful focused tests to inspect or extend:

- `tests/unit/test_physopt_portfolio.py`
  - Current old exact-selector recipe tests and fake Vivado session.
- `tests/unit/test_runtime_loop_fake.py`
  - Runtime loop fake tests for scripted physopt, promotion, rejection, and
    remeasurement.
- `tests/unit/test_action_registry.py`
  - Physopt action schema and executable action coverage.
- `tests/unit/test_equivalence.py`
  - Recipe certificate validation for physopt provenance.
- `tests/unit/test_history_artifacts.py`
  - Candidate history/provenance artifact expectations.
- `tests/evidence_fixtures.py`
  - Feature snapshot fixtures that must be updated to include the new generated
    group shape.
- Prompt-specific tests from Prompts 1-10 for generated group Tcl and feature
  snapshot artifact shape.

Do not inspect broad historical docs, `docs/legacy*`, `tools/phase*`, or
unrelated recipe/action code unless a focused failure requires it.

## Context

The final path-group strategy is critical-path clustering:

```text
top failing Vivado timing paths
-> recover per-net physical branch evidence with RapidWright
-> choose the worst uncovered seed path
-> find the best shared bottleneck on that seed path
-> emit a Vivado path group covering only failing seed paths through that bottleneck
-> fall back to an exact seed path when no shared bottleneck is proven or plausible
-> repeat
```

Path groups are built only from actual failing Vivado seed paths:

```text
No broad frontier discovery.
No launch/capture expansion beyond failing seed-path boundaries.
No arbitrary structural neighborhood.
No per-candidate timing validation.
No temporary timing-constraint mutation during discovery.
```

The controller promotes only improvements to the absolute contest-clock Fmax.
Do not change promotion or rejection semantics. The first selected group should
remain anchored to the absolute worst failing path because
`current_most_critical_group_id` points at the group containing that path when
any generated group exists.

## Group Shapes The Runtime Must Consume

There are two generated group kinds.

Clustered bottleneck group:

```text
PG_AUTO_i =
    seed path P
  + match_anchor physical branch evidence
  + emit_through Vivado object
  + covered failing seed paths
  + startpoints of covered seed paths
  + endpoints of covered seed paths
```

Tcl form:

```tcl
group_path -name PG_AUTO_i \
  -from    $from_set_i \
  -through $emit_through_i \
  -to      $to_set_i
```

Exact seed-boundary fallback:

```tcl
group_path -name PG_AUTO_i \
  -from $seed_startpoint \
  -to   $seed_endpoint
```

Fallback groups must be marked:

```text
group_kind = exact_seed_boundary
no_through_fallback = true
covered_seed_count = 1
emit_through = null
match_anchor = null
```

The generated Tcl normally resolves object sets before the `group_path`
command. For clustered groups, the expected pattern is:

```tcl
set PG_AUTO_0_FROM [get_pins -quiet {
  <covered seed startpoint pins>
}]

set PG_AUTO_0_TO [get_pins -quiet {
  <covered seed endpoint pins>
}]

set PG_AUTO_0_THROUGH [get_nets -quiet {
  <emit_through net>
}]

group_path -name PG_AUTO_0 \
  -from    $PG_AUTO_0_FROM \
  -through $PG_AUTO_0_THROUGH \
  -to      $PG_AUTO_0_TO
```

Use the resolver matching the `emit_through` object kind:

```text
net  -> get_nets
pin  -> get_pins
cell -> get_cells
```

Do not emit or execute a clustered group unless FROM, TO, and THROUGH resolve
non-empty and `group_width <= MAX_GROUP_WIDTH`. Do not emit or execute a
fallback group unless FROM and TO resolve non-empty.

## Current Behavior To Replace

The current runtime physopt path is still shaped around old exact selectors.
At the start of this prompt, expect code like this:

- `src/fpl26_agent/recipes/physopt_portfolio.py`
  - `resolve_selected_candidate_groups(...)` looks up selected
    `candidate_group_id` values.
  - `_validate_selector_for_physopt(...)` requires
    `exact_startpoint_to_endpoint`, rejects `through_data_pins`, and expects old
    selector validation metadata.
  - `_path_group_validation_by_id(...)` requires the old active
    `path_group_validation_export`.
  - `_validate_path_group_result_for_physopt(...)` expects `created`,
    `report_timing_group_succeeded`, `report_timing_path_count`,
    `cleanup_succeeded`, and `actual_group_path_from_pin`.
  - `_validate_generated_group_path_tcl(...)` rejects new multi-line Tcl,
    rejects `get_nets`, and requires the old exact pin helper calls.
  - `_build_group_path_command(...)` rebuilds an exact `-from/-to` command from
    `actual_group_path_from_pin` instead of using the generated Tcl.
- `src/fpl26_agent/sessions/vivado_session.py`
  - `run_physopt_design(...)` assumes generated `path_group_names` match
    `target_candidate_group_ids`.
  - `_validate_tcl_snippet(...)` rejects new multi-line generated group Tcl.
  - The candidate physopt script resolves timing reports by path group name, so
    it must be able to handle generated group names such as `PG_AUTO_0` even
    when the selected candidate ID is still a stable `pg_...` ID.
- `src/fpl26_agent/validation/recipe_certificates.py`
  - Physopt certificates currently assume generated path group names equal
    candidate IDs.

These old assumptions must not block new generated groups.

## Required Runtime Behavior

The controller interface remains:

```text
planner selects target_path_group_ids = [candidate_group_id, ...]
```

The selected candidate IDs must resolve through the feature snapshot:

```text
candidate_group_id
-> candidate_path_group_snapshot.candidate_path_groups[]
-> generated_vivado_path_group_name
-> generated_group_path_tcl
-> generated cleanup/default Tcl
-> phys_opt_design -path_groups {generated_vivado_path_group_name ...}
```

If the local implementation intentionally keeps
`generated_vivado_path_group_name == candidate_group_id`, preserve that. If
earlier prompts introduced names like `PG_AUTO_0`, support the distinction
between selection ID and Vivado path-group name. Do not require equality unless
the structured artifact contract explicitly guarantees equality.

Selected groups must be accepted when they are:

- clustered generated groups with valid generated `-from/-through/-to` Tcl,
- exact seed-boundary fallback groups with valid generated `-from/-to` Tcl.

Selected groups must be rejected with a clear failure reason when:

- the candidate ID is missing from the snapshot,
- generated Tcl is missing,
- generated Vivado path-group name is missing,
- cheap-resolution metadata says FROM or TO did not resolve,
- clustered cheap-resolution metadata says THROUGH did not resolve,
- `group_width` exceeds `MAX_GROUP_WIDTH`,
- the group kind is unsupported,
- generated Tcl contains commands outside the path-group creation contract,
- the selected group is not tied to the failing seed-pool generated groups.

Use specific reason constants where useful, for example:

```text
missing_generated_path_group_tcl
missing_generated_vivado_path_group_name
path_group_tcl_resolution_failed
unsupported_generated_path_group_kind
invalid_generated_path_group_tcl
invalid_physopt_candidate_group_selection
```

Use local naming if the repo already has a better convention.

## Generated Tcl Safety

Do not allow planners to provide arbitrary Tcl.

The action schema may still expose `vivado_tcl` for existing physopt command
validation, but path-group creation Tcl for generated candidates must come from
the feature snapshot/artifact for the selected candidate ID. Do not accept a
planner-provided raw `group_path` script as a substitute.

Update validation so it accepts the renderer-generated path-group Tcl shape
from Prompt 7 or Prompt 10, while still rejecting arbitrary Tcl. A valid
generated path-group script may contain:

```text
set <group>_FROM [get_pins -quiet {...}]
set <group>_TO [get_pins -quiet {...}]
set <group>_THROUGH [get_nets|get_pins|get_cells -quiet {...}]
group_path -name <generated_name> -from ... -through ... -to ...
group_path -name <generated_name> -from ... -to ...
```

The script must not contain:

```text
open_checkpoint
close_design
read_checkpoint
write_checkpoint
phys_opt_design
route_design
place_design
launch_runs
exec
source
file delete
set_false_path
set_multicycle_path
set_clock_groups
report_timing per candidate boundary during discovery
```

Semicolon-separated Tcl must remain rejected. Multi-line Tcl is allowed only
for renderer-generated group creation/cleanup scripts that pass structured
validation. Prefer validating against the structured group metadata and Tcl
renderer output rather than trusting regex alone.

If earlier prompts created a renderer helper that returns both create Tcl and
cleanup/default Tcl, use it. If cleanup Tcl is not yet present, add a small
prompt-scoped cleanup generator for the same predicate and verify the exact
Vivado semantics before using it. Cleanup must leave no temporary generated path
groups active after the scoped physopt attempt completes.

## Physopt Recipe Requirements

Update `PhysoptPortfolioRecipe` and helper functions so generated candidate
groups use the new snapshot fields.

Required behavior:

- `normalize_physopt_params(...)` still accepts `target_path_group_ids` as the
  planner/controller selection interface.
- `resolve_selected_candidate_groups(...)` looks up selected candidate IDs in
  the new `candidate_path_group_snapshot`.
- Selection should not depend on old exact `selector.validation` or old active
  `path_group_validation_export`.
- The selected group record should preserve:
  - `candidate_group_id`,
  - `generated_vivado_path_group_name`,
  - `group_kind`,
  - `no_through_fallback`,
  - `covered_seed_count`,
  - `group_width`,
  - `emit_through` summary,
  - Tcl resolution status,
  - generated create Tcl,
  - generated cleanup/default Tcl.
- `path_group_names` passed to `phys_opt_design -path_groups` must be generated
  Vivado path-group names, not blindly the candidate IDs when those differ.
- `target_candidate_group_ids` remain the selected candidate IDs for local
  timing/provenance correlation.
- `group_path_commands` must align by position with `target_candidate_group_ids`
  and create the corresponding generated Vivado path group.
- `cleanup_group_path_commands` must align by position and cleanup the same
  predicate/group.
- Exact seed-boundary fallback groups remain selectable and should emit no
  `-through`.
- Existing `vivado_path_groups` mode for pre-existing Vivado path groups must
  keep working.
- Global physopt without generated groups must keep working.

Do not add a DCP reopen solely for path-group creation. `PhysOptAction.execute`
currently requests `open_checkpoint_before_execution=False`; preserve that
default runtime behavior unless a focused existing fallback requires otherwise.

## Vivado Session Requirements

Update `run_physopt_design(...)` and its generated Tcl script only as much as
needed to consume the new generated group commands safely.

Required behavior:

- Accept generated `path_group_names` that may differ from selected
  `target_candidate_group_ids`, as long as the two sequences align by position.
- Continue rejecting mismatched counts.
- Continue validating Vivado path-group names with a tight name policy.
- Allow validated multi-line generated group creation/cleanup scripts.
- Keep local timing reports associated with the selected candidate IDs while
  resolving `report_timing -group` by the generated Vivado group name.
- Continue reporting global timing before and after physopt.
- Continue running `phys_opt_design` with whitelisted physical-only options.
- Continue cleaning up generated path groups after the attempt.
- Continue returning `CandidateGroupPhysOptRun` with:
  - `path_group_names`,
  - `target_candidate_group_ids`,
  - `group_path_commands`,
  - `cleanup_group_path_commands`,
  - local timing,
  - global timing,
  - report paths,
  - cleanup status.

Do not add discovery-time `group_path`, `set_false_path`, or per-candidate
`report_timing` calls. This seam changes action execution, not feature
extraction discovery.

## Provenance And Certificates

Update provenance and recipe certificate validation so it understands the new
generated candidate scope.

For generated candidate path groups, provenance should record:

```text
path_group_source = generated_candidate
target_candidate_group_ids = selected candidate IDs
path_group_names = generated Vivado path-group names
generated_group_kinds
no_through_fallback flags
covered_seed_counts
group_widths
emit_through summaries
path_group_tcl_resolution statuses
group_path_commands
cleanup_group_path_commands
physopt_command
local_timing keyed by candidate_group_id
global_timing
cleanup_succeeded
```

Do not dump huge generated Tcl blobs into high-level logs. It is fine for the
recipe certificate/provenance artifact to contain the exact create and cleanup
commands when that is already the established artifact contract, but summaries
should stay compact.

Update certificate checks so they no longer require:

```text
path_group_names == target_candidate_group_ids
exact_startpoint_to_endpoint selector validation
old active path_group_validation_export
actual_group_path_from_pin
single-line group_path Tcl
```

The certificate should still verify:

- generated candidate scopes have valid selected candidate IDs,
- generated candidate scopes have valid Vivado path-group names,
- selected IDs, generated path-group names, create commands, cleanup commands,
  and local timing entries are count-aligned,
- physopt command is deterministic and whitelisted,
- group-path commands are present for generated scopes,
- no group-path commands are present for global or existing-Vivado-group
  scopes,
- cleanup succeeded when generated groups were created,
- reports and timing summaries are present.

## Runtime And Planner Requirements

Do not change the core runtime loop promotion/rejection model.

The existing behavior should remain true:

- planners choose only registered actions,
- `ScriptedPlanner` may default `physopt.runtime` and `physopt.explore` to the
  current most-critical candidate group ID,
- action preparation validates params through the action registry,
- action execution writes a scratch candidate,
- promotion is decided only by the promotion gate,
- controller promotion/rejection behavior remains based on absolute
  contest-clock Fmax,
- rejected candidates restore clean best state,
- promoted candidates trigger remeasurement.

If the feature snapshot has no generated candidate groups, the default scripted
physopt action should remain global or no-target according to existing behavior.
Do not invent a fake target group.

## Benchmark Integration

Update `tools/feature_extraction/feature_extraction_benchmark.py` only where it
is directly relevant to this seam.

The `--exercise-physopt-integration` smoke should:

1. Use `current_most_critical_group_id` from the new production
   `candidate_path_group_snapshot`.
2. Select that candidate ID through the normal action/controller path.
3. Resolve the ID to generated group Tcl through the recipe.
4. Run scoped physopt using the generated Vivado group name.
5. Write `physopt_integration_smoke.json` with compact evidence that the
   selected group was:
   - clustered `-from/-through/-to`, or
   - fallback `-from/-to`.
6. Record the generated group kind, generated Vivado path-group name,
   `no_through_fallback`, covered seed count, group width, Tcl resolution
   status, and physopt command.

Do not save output DCPs by default. Do not run broad benchmark portfolios in
this prompt.

## Out Of Scope

Do not implement later seams in this prompt:

- cleanup/removal of old exact-selector extraction code,
- broad removal of compatibility fields,
- deleting old benchmark flags solely for cleanup,
- changing feature snapshot creation,
- changing branch extraction,
- changing path-group clustering,
- changing generated Tcl rendering except a focused cleanup helper if needed,
- changing RapidWright enrichment,
- changing LLM/planner policy,
- changing promotion gate semantics,
- changing checkpoint ownership or DCP loading.

Do not make path-group membership broader than the failing seed-pool generated
groups. Do not admit nearby paths, non-seed boundaries, or arbitrary structural
neighborhoods in runtime.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/recipes/physopt_portfolio.py`
  - Resolve selected IDs to new generated group metadata and commands, remove
    old exact-selector validation from the production generated-candidate path,
    update provenance summaries, and pass generated Vivado group names to
    physopt.
- `src/fpl26_agent/sessions/vivado_session.py`
  - Accept validated multi-line generated group Tcl, allow generated group names
    distinct from candidate IDs, and report local timing by selected candidate
    ID while resolving the generated Vivado group name.
- `src/fpl26_agent/validation/recipe_certificates.py`
  - Update physopt recipe certificate validation for selected candidate IDs vs
    generated Vivado path-group names.
- `src/fpl26_agent/actions/physopt.py`
  - Only if the params schema needs a narrow compatibility update.
- `src/fpl26_agent/planning/scripted.py`
  - Only if the default current-most-critical lookup needs to tolerate the new
    feature snapshot wrapper shape.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Update the physopt integration smoke artifact and checks.
- `tests/evidence_fixtures.py`
  - Update fixtures to include clustered and exact fallback generated group
    shapes.
- `tests/unit/test_physopt_portfolio.py`
  - Focused recipe selection, Tcl validation, and fake session tests.
- `tests/unit/test_runtime_loop_fake.py`
  - Runtime fake tests with the new artifact shape.
- `tests/unit/test_equivalence.py`
  - Recipe certificate tests for new provenance shape.
- `tests/unit/test_history_artifacts.py`
  - Only if provenance/history shape changes.
- `tests/unit/test_action_registry.py`
  - Only if the action schema changes.

Any additional file change must be justified in the final response and must
stay strictly tied to Prompt 11.

## Unit Test Requirements

Add or update focused tests for the new controller/runtime handoff.

Cover at least:

- selected clustered generated group resolves from `candidate_group_id` to a
  generated Vivado path-group name and `-from/-through/-to` create Tcl,
- selected exact seed-boundary fallback resolves from `candidate_group_id` to a
  generated Vivado path-group name and `-from/-to` create Tcl,
- exact fallback groups remain selectable without `emit_through`,
- the recipe no longer requires old `path_group_validation_export` for new
  generated group snapshots,
- old exact selector validation no longer blocks `critical_path_branch_cluster`
  or `exact_seed_boundary`,
- generated multi-line Tcl from the renderer is accepted,
- arbitrary or unsafe Tcl is rejected,
- missing generated Tcl is rejected with a clear reason,
- failed cheap-resolution metadata is rejected,
- generated Vivado path-group names may differ from selected candidate IDs and
  are used for `phys_opt_design -path_groups`,
- `target_candidate_group_ids` remain candidate IDs in provenance and local
  timing summaries,
- existing global physopt without path groups still works,
- existing pre-existing Vivado path-group mode still works,
- runtime loop fake tests pass with the new snapshot fixture,
- scripted planner still defaults to `current_most_critical_group_id`,
- promotion/rejection behavior remains based on absolute contest Fmax and is
  not changed by this prompt,
- recipe certificates validate the new generated candidate provenance and still
  reject malformed generated group scopes.

Run focused tests, adjusting file names to match where you placed coverage:

```powershell
python -m pytest tests\unit\test_physopt_portfolio.py tests\unit\test_runtime_loop_fake.py tests\unit\test_equivalence.py -q
```

Run these regression tests if touched:

```powershell
python -m pytest tests\unit\test_action_registry.py tests\unit\test_history_artifacts.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with runtime measurement and
physopt integration enabled. Prefer `vexriscv_re-place_2025.1`; use
`amd_mini-isp_2025.1` if the preferred DCP is unavailable.

Example command:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_11_controller_integration_$stamp" `
  --max-paths 50 `
  --nworst 3 `
  --top-k-candidate-groups 3 `
  --timing-path-branch-pair-scan-limit 64 `
  --timing-path-segment-fallback-limit 8 `
  --rw-max-net-pips-for-branch-geometry 4096 `
  --rw-max-branch-walk-pips 1024 `
  --rw-hot-net-evaluation-limit 5 `
  --rw-max-hot-net-sink-pins 128 `
  --exercise-runtime-measurement `
  --exercise-physopt-integration `
  --physopt-action physopt.runtime
```

Do not add `--save-output-dcp` unless needed to debug a failure.

If the first small DCP produces only fallback groups, the benchmark can still
prove fallback runtime integration. Clustered runtime integration must then be
covered by focused tests. If the first small DCP produces a clustered group, the
benchmark must prove that the selected group uses `-from/-through/-to`.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status,
- case `logs/timeline.md`,
- `candidate_path_group_snapshot.json`,
- generated Tcl artifact,
- Tcl resolution artifact,
- `physopt_integration_smoke.json`,
- `post_physopt_feature_extraction.json`,
- recipe provenance/certificate artifacts for the physopt attempt,
- benchmark summary JSON/Markdown.

Success for this prompt means:

- the normal controller/action path selects a generated candidate group by ID,
- selected ID resolves to the generated Tcl from the feature snapshot,
- clustered groups use `-from/-through/-to`,
- fallback groups use `-from/-to`,
- scoped physopt uses the generated Vivado path-group name,
- no temporary discovery constraints are present,
- no DCP reopen is introduced solely for path-group creation,
- exact seed-boundary fallback groups remain selectable,
- promotion/rejection behavior remains based on absolute contest Fmax.

If real tools or DCPs are unavailable, document the environment blocker in the
final response. Do not claim benchmark proof from a skipped run or dry run.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to
make the run pass.

A failing check should generally be preserved and the implementation fixed when
it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed,
- the new intended behavior is documented,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect
selected group lookup, generated Tcl validation, generated Vivado group names,
physopt command construction, cleanup, local timing reports, recipe
certificates, promotion/rejection, artifact writing, imports, or timeline
events.

Do not treat suspicious outputs as success. In particular, investigate:

- selected candidate ID missing from snapshot,
- physopt command using a candidate ID when the generated Vivado group name is
  different,
- clustered groups losing `-through`,
- fallback groups unexpectedly gaining `-through`,
- old `path_group_validation_export` being required for a new generated group,
- generated Tcl accepted from planner params instead of snapshot artifacts,
- unsafe Tcl accepted by validation,
- cleanup failure ignored,
- promotion gate behavior changing for non-Fmax reasons.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples,
or other authoritative sources to verify implementation details.

If exact behavior depends on Vivado `group_path`, `get_path_groups`,
`report_timing -group`, `phys_opt_design -path_groups`, Tcl cleanup semantics,
recipe certificate artifacts, or benchmark command behavior, verify those APIs
locally or against official documentation. Do not rely on memory for external
API behavior.

Mention any external sources used in the final response.

## Completion Criteria

You may finish only when:

- runtime/controller selection still uses candidate group IDs,
- selected candidate IDs resolve to generated Vivado path-group Tcl for the new
  predicate shape,
- scoped physopt can create/source the generated `group_path` commands without
  relying on old exact selector validation,
- clustered groups resolve to new `-from/-through/-to` Tcl,
- fallback groups resolve to `-from/-to` Tcl,
- exact seed-boundary fallback groups remain selectable,
- no temporary discovery constraints are introduced,
- no DCP reopen is introduced solely for path-group creation,
- old single-line exact `-from/-to` validation no longer blocks new generated
  groups,
- existing runtime loop fake tests pass with the new artifact shape,
- controller promotion/rejection behavior remains based on absolute contest
  Fmax,
- changes are limited to the files required for Prompt 11,
- relevant requirements from `context.md` are preserved,
- any external API or tool behavior used by the implementation has been
  verified,
- focused tests pass,
- the lightweight feature extraction benchmark physopt integration smoke passes
  on a small DCP, or a real environment blocker is investigated and reported,
- benchmark outputs/logs are inspected when the benchmark runs,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what sources
  or docs were used, and what remains intentionally deferred to Seam 12.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction_reimplementation/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction_reimplementation/implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction_reimplementation/path_group_implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction_reimplementation/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the feature extraction benchmark in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or “maybe later” implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Do not treat “we collected the unresolved cases” as completion. Any unresolved cases must either be properly handled, explicitly justified as out of scope with evidence from the implementation plan, neighboring prompts, or documented deviations, or converted into actionable failures/tests so they cannot be silently ignored.
Example: If you have buckets containing things like; sink_pin_unresolved, source_pin_unresolved and net_unresolved then non zero counts should be a RED flag, especially when these counts are high. Treat this as a potential issue, find the root cause and argue if any improvements can be made.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.
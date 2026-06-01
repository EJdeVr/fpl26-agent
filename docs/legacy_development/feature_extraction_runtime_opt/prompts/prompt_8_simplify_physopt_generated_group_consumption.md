Prompt 8

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado must be requested to run outside of the sandbox; otherwise they will not work.

## Objective

Simplify physopt generated-group consumption so physopt uses finalized generated path groups without preserving the old Tcl-resolution contract.

By this prompt, feature extraction should already finalize generated groups before the planner sees them:

- clustered groups have an exact-resolved `emit_through`,
- exact seed-boundary fallback groups have no `emit_through`,
- selected groups carry finalized structured specs or finalized `group_path_command` / `cleanup_group_path_command`.

Physopt should not inspect emit-through resolution diagnostics. It should not read `generated_tcl_resolution`. It should not perform first-time group resolution after the planner chooses a group. Its job is to select planner-visible generated groups, validate that the selected groups are finalized enough to create active Vivado path-group state, pass the final commands to the Vivado session, and record the selected group IDs and actual commands used.

Keep this prompt small and focused on the physopt action boundary. Do not use it as an excuse to refactor DCP loading, feature extraction, timing export, clustering, or promotion logic.

## Context To Preserve

The runtime architecture is:

- Python runtime owns planning, action dispatch, checkpoint/tool-state coordination, candidate records, and promotion orchestration.
- Vivado remains the signoff, timing, legality, repair, hold, pulse-width, physopt, and promotion oracle.
- Planners choose only registered actions. They must never emit arbitrary Tcl.
- Runtime mutation must flow through executable action objects and deterministic recipes.
- Actual active `group_path` creation remains action-time state mutation inside the physopt action.

The larger feature-extraction rewrite removed the expensive feature-time generated Tcl resolution path:

- old artifact: `path_group_tcl_resolution.json`,
- old candidate field: `generated_tcl_resolution`,
- old recipe/provenance field: `path_group_tcl_resolution_statuses`,
- old failure code: `PATH_GROUP_TCL_RESOLUTION_FAILED`,
- old helper functions: `_generated_tcl_resolution(...)` and `_validate_generated_tcl_resolution(...)`.

That old path revalidated `from_set`, `to_set`, and `group_width` in Vivado and carried resolution statuses into physopt. That is now unnecessary and should be deleted. `from_set` / `to_set` are Vivado-derived timing seed pins, `group_width` is a Python invariant, and `emit_through` was resolved before the planner saw the group.

Important distinction:

- Feature extraction owns exact emit-through resolution and final group spec creation.
- Physopt owns action-time active `group_path` creation/cleanup using finalized commands/specs.
- Physopt must not consume or depend on `path_group_emit_through_resolution.json`; that artifact is diagnostic proof, not an action-time contract.

## Scope

This prompt is responsible for:

- removing old generated Tcl resolution checks from `src/fpl26_agent/recipes/physopt_portfolio.py`,
- removing `_generated_tcl_resolution`, `_validate_generated_tcl_resolution`, and `PATH_GROUP_TCL_RESOLUTION_FAILED`,
- stopping all reads of `generated_tcl_resolution`,
- stopping all writes of `path_group_tcl_resolution_statuses`,
- consuming only finalized generated group specs or finalized `group_path_command` / `cleanup_group_path_command`,
- keeping actual `group_path` creation and cleanup inside the physopt action,
- updating recipe provenance and certificate/schema validation to record selected generated group IDs and actual group-path commands used, without old resolution statuses,
- updating tests and fixtures that currently require old resolution status fields.

This prompt is intentionally out of scope for:

- changing DCP loading or checkpoint ownership,
- changing feature extraction path-group creation,
- changing sequential emit-through resolution,
- adding emit-through status checks in physopt,
- changing planner behavior beyond what is needed to pass selected generated group IDs,
- changing promotion gate semantics except for certificate/schema field updates tied to this prompt,
- doing large-design hardening. Large-design proof is a later chunk.

## Files To Inspect

Start with these files only, then inspect direct callers/tests as needed:

- `docs/feature_extraction/implementation_plan.md`
  - Read Chunk 8, "Simplify Physopt Generated-Group Consumption."
- `docs/feature_extraction/context.md`
  - Read the `physopt_portfolio.py` section, the `vivado_session.py` section, the artifact contract, the Chunk 8 section, and the caveat that active `group_path` creation remains action-time mutation.
- `src/fpl26_agent/recipes/physopt_portfolio.py`
  - Primary implementation target. Remove old resolution reads/checks and consume finalized commands/specs.
- `src/fpl26_agent/sessions/vivado_session.py`
  - Reference for action-time `group_path` command execution, cleanup execution, command alignment checks, and Tcl snippet safety validation.
- `schemas/recipe_provenance.schema.json`
  - Remove `path_group_tcl_resolution_statuses`; keep/require command fields where generated groups are selected.
- `src/fpl26_agent/validation/recipe_certificates.py`
  - Update physopt certificate validation so selected generated group IDs and command lists remain required/aligned, but old resolution statuses are not required or inspected.
- `tests/unit/test_physopt_portfolio.py`
  - Main unit coverage for selected generated group consumption and failure behavior.
- `tests/unit/test_equivalence.py` and `tests/golden/test_recipe_provenance_schema.py`
  - Update fixture/provenance expectations that still include old resolution status fields.
- `tests/evidence_fixtures.py`
  - Update candidate group fixtures to use finalized command/spec fields and remove `generated_tcl_resolution`.
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - Editing this tool is allowed if needed to create a small production-like benchmark path that selects a generated group and exercises physopt consumption.

Do not inspect broad unrelated suites unless a targeted test failure points there.

## Required Behavior

Physopt generated-group selection should work like this:

1. Planner/action params provide `target_path_group_ids`.
2. `resolve_selected_candidate_groups(...)` finds those IDs in the current candidate path-group snapshot.
3. Missing or unknown selected group IDs still fail with the existing invalid selection behavior.
4. The selected group must be a generated path-group kind:
   - `critical_path_branch_cluster`, or
   - `exact_seed_boundary`.
5. The selected group must be finalized:
   - clustered group: has final `emit_through` and final command/spec,
   - fallback group: has no `emit_through` and final command/spec with no `-through`.
6. Physopt reads final `group_path_command` and `cleanup_group_path_command`, or renders them from an already-finalized structured spec if the local contract chose structured specs instead of storing command text.
7. Physopt validates command safety and structural consistency before passing commands to `VivadoSession.run_physopt_design(...)`.
8. `VivadoSession.run_physopt_design(...)` creates active `group_path` state immediately before `phys_opt_design` and runs cleanup after.
9. Provenance records selected generated group IDs, Vivado path group names, final command strings, and existing group metadata such as kind, fallback flag, covered seed count, width, and emit-through summary.

Do not add a check like `emit_through_resolution_status == ok` in physopt. That is clutter because unresolved clustered groups should never reach the planner-visible snapshot after Prompt 7. If a selected clustered group lacks final `emit_through` or final command/spec fields, treat the snapshot as malformed or the group selection as invalid.

## Command Consumption Contract

Prefer the clean final fields:

```text
group_path_command
cleanup_group_path_command
```

If the feature snapshot instead stores a finalized structured group spec, physopt may render command text from that spec using the deterministic renderer already owned by the feature/path-group code. That render must not require Vivado and must not read resolution diagnostics.

Do not depend on old fields:

```text
generated_tcl_resolution
path_group_tcl_resolution_status
path_group_tcl_resolution_statuses
```

Avoid keeping `generated_group_path_tcl` as the primary contract if Prompt 7 already introduced the cleaner final command field names. If existing code still has `generated_group_path_tcl`, migrate physopt consumption and fixtures to the current final command contract rather than preserving the old field as a fallback.

Keep command safety validation. This is not legacy resolution clutter; it protects the action boundary from arbitrary Tcl. The final commands should be constrained to deterministic `group_path` creation/cleanup shape and safe `get_pins` / `get_nets` / `get_cells` command substitutions.

## Provenance And Certificates

Update physopt scope/provenance data:

- remove `path_group_tcl_resolution_statuses`,
- remove `path_group_tcl_resolution_status` from selected-group validation summaries,
- keep `target_candidate_group_ids`,
- keep `path_group_names`,
- keep `group_path_commands`,
- keep `cleanup_group_path_commands`,
- keep selected metadata that is still useful:
  - `generated_group_kinds`,
  - `no_through_fallback_flags`,
  - `covered_seed_counts`,
  - `group_widths`,
  - `emit_through_summaries`.

Promotion certificates should still prove:

- generated candidate scope lists selected candidate group IDs,
- generated candidate scope uses matching Vivado path group names,
- command lists are present for generated candidate scope,
- command list lengths match selected group count,
- command strings are the actual commands passed to Vivado,
- non-generated scopes do not carry generated command lists.

Do not add emit-through resolution diagnostics to recipe provenance or certificates.

## Implementation Guidance

In `physopt_portfolio.py`:

- remove `PATH_GROUP_TCL_RESOLUTION_FAILED`,
- remove `SelectedCandidatePathGroup.tcl_resolution`,
- remove `resolution_statuses` from scope data,
- remove resolution status from `SelectedCandidatePathGroup.validation_summary()`,
- remove `_generated_tcl_resolution(...)`,
- remove `_validate_generated_tcl_resolution(...)`,
- stop reading `generated_tcl_resolution` inside `_resolve_generated_predicate_group(...)`,
- require or render final command fields,
- keep validation that selected groups are well-formed:
  - valid candidate ID,
  - valid generated Vivado group name,
  - valid generated group kind,
  - valid fallback/no-through shape,
  - `covered_seed_path_ids` includes `seed_path_id`,
  - `group_width == len(from_set) * len(to_set)`,
  - `group_width <= max_group_width`,
  - clustered groups have final `emit_through`,
  - fallback groups have no `emit_through`,
  - command text is safe and structurally matches the group.

In `vivado_session.py`:

- keep action-time command execution and cleanup inside `run_physopt_design(...)`,
- keep alignment checks between target IDs, path group names, create commands, and cleanup commands,
- keep Tcl snippet safety checks,
- do not accept arbitrary planner-supplied Tcl.

Only edit `vivado_session.py` if the final command field names or tests require a small interface cleanup. Do not refactor session lifecycle, DCP loading, or physopt report generation.

In schemas/tests:

- remove old resolution status fields,
- update required fields and examples to use final command fields,
- keep tests that assert missing/unknown selected group IDs fail,
- replace tests that expected `path_group_tcl_resolution_failed` with tests that assert malformed or non-finalized selected groups fail under the current invalid snapshot/selection reason.

## Tests

Rewrite tests that only preserve the old generated Tcl resolution contract. Do not delete failing checks just to make the suite pass.

Add or update narrow tests that prove:

- selecting a planner-visible generated clustered group returns the expected `group_path_command` and `cleanup_group_path_command`,
- selecting an exact seed-boundary fallback returns commands without `-through`,
- missing/unknown selected group IDs still fail,
- malformed selected generated groups fail when final command/spec fields are missing,
- `resolve_selected_candidate_groups(...)` does not read `generated_tcl_resolution`,
- `SelectedCandidatePathGroup` has no `tcl_resolution` field,
- recipe provenance no longer writes `path_group_tcl_resolution_statuses`,
- selected-group validation summaries no longer include `path_group_tcl_resolution_status`,
- recipe certificate validation still requires command lists for generated candidate scope,
- promotion/equivalence fixtures still record selected generated group IDs and actual group-path commands used.

Useful targeted commands:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_physopt_portfolio.py tests\unit\test_equivalence.py tests\golden\test_recipe_provenance_schema.py -q
```

If schema or fixture changes touch adjacent validation files, add the narrow affected tests. Do not run broad unrelated suites merely to understand this prompt.

A test may be rewritten only when it asserts intentionally removed behavior and the replacement test covers the new intended behavior. A test may be removed only when it is obsolete and replacement coverage exists where appropriate. Explain rewrites/removals in the final response.

## Benchmark Verification

Run a lightweight real benchmark that exercises physopt generated-group consumption on a small DCP. Use one of:

- `amd_mini-isp_2025.1`
- `vexriscv_re-place_2025.1`

Preferred command shape:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1 --compile-worker auto
```

Request this benchmark outside the sandbox because it involves Vivado.

If the current scripted benchmark path does not select a generated `PG_AUTO_*` group, add a narrow benchmark mode/manifest scenario or temporary test hook that uses the production loop and selects a planner-visible generated group. Editing the benchmark tool is allowed for this purpose as long as other benchmark functionality is not broken.

Inspect the resulting benchmark output, especially:

- candidate result/provenance JSON,
- recipe certificate or equivalence evidence,
- physopt reports/provenance,
- feature extraction candidate snapshot,
- benchmark timeline/logs.

The benchmark proves success when:

- a selected generated group produces the expected final `group_path` create command,
- the matching cleanup command is passed and cleanup succeeds,
- selected generated group IDs and actual commands used are recorded in provenance/certificates,
- `path_group_tcl_resolution_statuses` is absent,
- `generated_tcl_resolution` is not read by physopt,
- no physopt code performs first-time emit-through resolution,
- missing/unknown selected IDs still fail in targeted tests.

A regression includes:

- physopt still requiring `generated_tcl_resolution`,
- provenance still writing `path_group_tcl_resolution_statuses`,
- unresolved clustered groups being accepted as selected generated groups,
- command lists missing or not aligned with selected group IDs,
- action params or planner output being allowed to inject arbitrary Tcl,
- group_path creation moving out of the action-time Vivado session flow.

Benchmark failures must be investigated. Do not hand-wave failures that affect this prompt's required behavior.

## External References

Internet usage is allowed. Use online documentation, upstream source references, API docs, vendor docs, examples, or issue trackers whenever useful.

If you depend on exact Vivado `group_path` or `phys_opt_design -path_groups` behavior, Tcl command syntax, JSON schema behavior, benchmark command behavior, or certificate/provenance format details, verify the exact behavior from local API references, official documentation, upstream source, or authoritative external sources before implementation. Do not rely on memory for external APIs.

## Completion Criteria

You may finish only after:

- physopt no longer reads `generated_tcl_resolution`,
- `_generated_tcl_resolution`, `_validate_generated_tcl_resolution`, and `PATH_GROUP_TCL_RESOLUTION_FAILED` are removed,
- `path_group_tcl_resolution_statuses` is removed from provenance/schema/tests,
- selected generated groups are consumed only from finalized command fields or finalized structured specs,
- action-time `group_path` creation and cleanup remain inside the physopt action/session flow,
- selected generated group IDs and actual group-path commands used remain recorded in provenance/certificates,
- missing/unknown selected group IDs still fail,
- targeted tests pass,
- the lightweight physopt generated-group benchmark has run outside the sandbox or an environment blocker is clearly reported,
- benchmark outputs/logs/artifacts have been inspected for this prompt's invariants,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- changes are limited to files needed for this prompt,
- the final response summarizes what changed, how it was verified, what docs/sources were used, and what remains intentionally deferred.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction//implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction/prompts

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